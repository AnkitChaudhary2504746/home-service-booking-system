"""Database queries for bookings. No business rules here."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import and_, func, not_, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, selectinload

from app.modules.bookings.models import Booking, BookingCounter, BookingStatus

FINISHED = (BookingStatus.COMPLETED, BookingStatus.CANCELLED)


class BookingRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def add(self, booking: Booking) -> None:
        self._db.add(booking)

    def next_number(self, year: int) -> int:
        """Take the next Booking ID number. Other bookings wait, so no number is used twice."""
        return self._db.execute(
            insert(BookingCounter)
            .values(year=year, last_number=1)
            .on_conflict_do_update(
                index_elements=[BookingCounter.year],
                set_={"last_number": BookingCounter.last_number + 1},
            )
            .returning(BookingCounter.last_number)
        ).scalar_one()

    def get(self, reference: str) -> Booking | None:
        return self._db.scalar(select(Booking).where(Booking.reference == reference))

    def get_for_update(self, reference: str) -> Booking | None:
        """Lock only the booking row, so simultaneous changes to it wait for each other.

        The lock comes first and alone. In one query with the provider, a booking that gets
        another provider while we wait would look as if it did not exist.

        The history is loaded now. Loading it later would send half-finished changes to the
        database too early, before the service layer is ready to handle a conflict.
        """
        self._db.execute(select(Booking.id).where(Booking.reference == reference).with_for_update())
        return self._db.scalar(
            select(Booking)
            .where(Booking.reference == reference)
            .options(selectinload(Booking.history))
            .execution_options(populate_existing=True)
        )

    def list(
        self,
        *,
        status: BookingStatus | None,
        customer_id: int | None,
        provider_id: int | None,
        service_id: int | None,
        starts_from: datetime | None,
        starts_before: datetime | None,
        needs_new_time: bool | None,
        is_late: bool | None,
        search: str | None,
        newest_first: bool,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[Booking], int]:
        """Return one page of matching bookings and the total number of matches."""
        filters = []
        if status is not None:
            filters.append(Booking.status == status)
        if customer_id is not None:
            filters.append(Booking.customer_id == customer_id)
        if provider_id is not None:
            filters.append(Booking.provider_id == provider_id)
        if service_id is not None:
            filters.append(Booking.service_id == service_id)
        if starts_from is not None:
            filters.append(Booking.starts_at >= starts_from)
        if starts_before is not None:
            filters.append(Booking.starts_at < starts_before)
        if needs_new_time is not None:
            filters.append(Booking.needs_new_time == needs_new_time)
        if is_late is not None:
            filters.append(Booking.is_late == is_late)
        if search:
            filters.append(
                or_(
                    Booking.reference.icontains(search, autoescape=True),
                    Booking.contact_name.icontains(search, autoescape=True),
                )
            )

        total = self._db.scalar(select(func.count()).select_from(Booking).where(*filters)) or 0
        order = (Booking.starts_at, Booking.id)
        bookings = self._db.scalars(
            select(Booking)
            .where(*filters)
            .order_by(*(column.desc() if newest_first else column for column in order))
            .limit(limit)
            .offset(offset)
        ).all()
        return bookings, total

    def list_for_customer(
        self, customer_id: int, *, upcoming: bool, now: datetime, limit: int, offset: int
    ) -> tuple[Sequence[Booking], int]:
        # A visit that never took place because the provider was away is still to come.
        is_upcoming = or_(
            and_(Booking.status.not_in(FINISHED), Booking.ends_at > now), Booking.needs_new_time
        )
        filters = (
            Booking.customer_id == customer_id,
            is_upcoming if upcoming else not_(is_upcoming),
        )
        total = self._db.scalar(select(func.count()).select_from(Booking).where(*filters)) or 0
        order = (Booking.starts_at, Booking.id)
        bookings = self._db.scalars(
            select(Booking)
            .where(*filters)
            .order_by(*(column if upcoming else column.desc() for column in order))
            .limit(limit)
            .offset(offset)
        ).all()
        return bookings, total
