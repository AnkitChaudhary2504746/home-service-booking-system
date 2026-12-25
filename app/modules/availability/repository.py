"""Database queries for working hours and time off. No business rules here."""

from collections.abc import Collection, Iterable, Sequence
from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.modules.availability.models import TimeOff, Weekday, WorkingHours


class AvailabilityRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def list_working_hours(self, provider_id: int) -> Sequence[WorkingHours]:
        return self._db.scalars(
            select(WorkingHours).where(WorkingHours.provider_id == provider_id)
        ).all()

    def replace_working_hours(self, provider_id: int, periods: Iterable[WorkingHours]) -> None:
        self._db.execute(delete(WorkingHours).where(WorkingHours.provider_id == provider_id))
        self._db.add_all(periods)

    def list_working_hours_on(
        self, provider_ids: Collection[int], weekday: Weekday
    ) -> Sequence[WorkingHours]:
        return self._db.scalars(
            select(WorkingHours)
            .where(WorkingHours.provider_id.in_(provider_ids), WorkingHours.weekday == weekday)
            .order_by(WorkingHours.start_time)
        ).all()

    def find_with_working_hours(self, provider_ids: Collection[int]) -> set[int]:
        """Which of these providers have any weekly hours at all?"""
        return set(
            self._db.scalars(
                select(WorkingHours.provider_id)
                .where(WorkingHours.provider_id.in_(provider_ids))
                .distinct()
            )
        )

    def add_time_off(self, time_off: TimeOff) -> None:
        self._db.add(time_off)

    def get_time_off(self, provider_id: int, time_off_id: int) -> TimeOff | None:
        return self._db.scalar(
            select(TimeOff).where(TimeOff.id == time_off_id, TimeOff.provider_id == provider_id)
        )

    def delete_time_off(self, time_off: TimeOff) -> None:
        self._db.delete(time_off)

    def list_time_off(
        self, provider_id: int, *, ends_after: datetime | None, limit: int, offset: int
    ) -> tuple[Sequence[TimeOff], int]:
        """Return one page of time off and the total number of matches."""
        filters = [TimeOff.provider_id == provider_id]
        if ends_after is not None:
            filters.append(TimeOff.ends_at > ends_after)

        total = self._db.scalar(select(func.count()).select_from(TimeOff).where(*filters)) or 0
        time_off = self._db.scalars(
            select(TimeOff)
            .where(*filters)
            .order_by(TimeOff.starts_at, TimeOff.id)
            .limit(limit)
            .offset(offset)
        ).all()
        return time_off, total

    def list_time_off_between(
        self, provider_ids: Collection[int], start: datetime, end: datetime
    ) -> Sequence[TimeOff]:
        return self._db.scalars(
            select(TimeOff).where(
                TimeOff.provider_id.in_(provider_ids),
                TimeOff.starts_at < end,
                TimeOff.ends_at > start,
            )
        ).all()
