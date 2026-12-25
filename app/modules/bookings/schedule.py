"""Booked time, for modules that need to know when providers are busy.

Read-only, and separate from service.py: the booking rules use availability, and
availability uses this file, so neither has to import the other's rules.
"""

from collections.abc import Collection, Sequence
from datetime import datetime

from sqlalchemy import Row, func, select
from sqlalchemy.orm import Session

from app.modules.bookings.models import Booking, BookingStatus

FINISHED = (BookingStatus.COMPLETED, BookingStatus.CANCELLED)


class BookingSchedule:
    def __init__(self, db: Session) -> None:
        self._db = db

    def list_between(
        self,
        provider_ids: Collection[int],
        start: datetime,
        end: datetime,
        *,
        ignore_booking_id: int | None = None,
    ) -> Sequence[Row[tuple[int, datetime, datetime]]]:
        """Rows with provider_id, starts_at and ends_at for every booking that takes up time."""
        query = select(Booking.provider_id, Booking.starts_at, Booking.ends_at).where(
            *self._takes_time(provider_ids, start, end)
        )
        if ignore_booking_id is not None:
            query = query.where(Booking.id != ignore_booking_id)
        return self._db.execute(query).all()

    def count_by_provider(
        self, provider_ids: Collection[int], start: datetime, end: datetime
    ) -> dict[int, int]:
        """How many bookings each provider has. Providers without any are left out."""
        rows = self._db.execute(
            select(Booking.provider_id, func.count())
            .where(*self._takes_time(provider_ids, start, end))
            .group_by(Booking.provider_id)
        )
        return {provider_id: count for provider_id, count in rows}

    def list_open_references(self, provider_id: int, start: datetime, end: datetime) -> list[str]:
        """Booking IDs of jobs that are not finished yet."""
        return list(
            self._db.scalars(
                select(Booking.reference)
                .where(
                    *self._takes_time([provider_id], start, end), Booking.status.not_in(FINISHED)
                )
                .order_by(Booking.starts_at)
            )
        )

    @staticmethod
    def _takes_time(provider_ids: Collection[int], start: datetime, end: datetime) -> tuple:
        return (
            Booking.provider_id.in_(provider_ids),
            Booking.status != BookingStatus.CANCELLED,
            Booking.starts_at < end,
            Booking.ends_at > start,
        )
