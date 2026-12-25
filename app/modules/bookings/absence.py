"""Changes to a provider that can leave jobs behind, together with those jobs.

Time off, shorter hours, a service they no longer do, or a deactivation. Separate from the rules
for providers and availability: those must not know about changing bookings, because the booking
rules already depend on them.
"""

from collections.abc import Iterable
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.modules.availability.models import Weekday
from app.modules.availability.schemas import (
    JobHandover,
    TimeOffCreate,
    TimeOffCreated,
    WeeklySchedule,
)
from app.modules.availability.service import AvailabilityService
from app.modules.bookings.models import Booking
from app.modules.bookings.schedule import BookingSchedule
from app.modules.bookings.service import BookingService
from app.modules.business.service import BusinessSettingsService
from app.modules.providers.models import Provider
from app.modules.providers.schemas import ProviderUpdate
from app.modules.providers.service import ProviderService


class AbsencePlanner:
    """Every `preview_...` says what would happen to the jobs, and changes nothing."""

    def __init__(self, db: Session) -> None:
        self._availability = AvailabilityService(db)
        self._bookings = BookingService(db)
        self._business = BusinessSettingsService(db)
        self._providers = ProviderService(db)
        self._schedule = BookingSchedule(db)

    # Time off

    def preview_time_off(self, provider_id: int, data: TimeOffCreate) -> list[JobHandover]:
        self._providers.get_provider(provider_id)
        period = self._availability.to_period(data)
        return self._bookings.preview_handovers(
            self._list_jobs(provider_id, period.start, period.end)
        )

    def add_time_off(self, provider_id: int, data: TimeOffCreate) -> TimeOffCreated:
        time_off = self._availability.add_time_off(provider_id, data)
        # From here on, nobody can book this time. Each job is saved on its own, and one that
        # could not be solved stays marked, so an interruption loses nothing.
        jobs = self._settle(self._list_jobs(provider_id, time_off.starts_at, time_off.ends_at))
        return TimeOffCreated(**time_off.model_dump(), jobs=jobs)

    def remove_time_off(self, provider_id: int, time_off_id: int) -> None:
        self._availability.remove_time_off(provider_id, time_off_id)
        self.settle(provider_id)

    # Weekly hours

    def preview_working_hours(
        self, provider_id: int, schedule: WeeklySchedule
    ) -> list[JobHandover]:
        self._providers.get_provider(provider_id)
        jobs = [job for job in self._list_jobs(provider_id) if not self._fits(job, schedule)]
        # Without any hours, this provider can never be booked again.
        without = None if schedule.working_hours else provider_id
        return self._bookings.preview_handovers(jobs, without=without)

    def set_working_hours(self, provider_id: int, schedule: WeeklySchedule) -> WeeklySchedule:
        saved = self._availability.set_working_hours(provider_id, schedule)
        self.settle(provider_id)
        return saved

    # Services, and the whole provider

    def preview_update(self, provider_id: int, data: ProviderUpdate) -> list[JobHandover]:
        self._providers.get_provider(provider_id)
        jobs = self._list_jobs(provider_id)
        if data.is_active is not False:
            kept = data.service_ids
            jobs = [job for job in jobs if kept is not None and job.service_id not in kept]
        return self._bookings.preview_handovers(jobs, without=provider_id)

    def update_provider(self, provider_id: int, data: ProviderUpdate) -> Provider:
        provider = self._providers.update_provider(provider_id, data)
        if data.model_fields_set & {"is_active", "service_ids"}:
            self.settle(provider_id)
        return provider

    # All of them

    def settle(self, provider_id: int) -> list[JobHandover]:
        """Find a way for every job this provider cannot do, and give the all-clear for others."""
        self._providers.get_provider(provider_id)
        return self._settle(self._list_jobs(provider_id))

    def _settle(self, jobs: Iterable[Booking]) -> list[JobHandover]:
        references = [job.reference for job in jobs]  # Each one is read again when it is locked.
        handovers = [self._bookings.settle(reference) for reference in references]
        return [handover for handover in handovers if handover]

    def _list_jobs(
        self, provider_id: int, start: datetime | None = None, end: datetime | None = None
    ) -> list[Booking]:
        """Without visits from the past: nobody should get an email about last week."""
        now = datetime.now(UTC)
        if start is None:
            jobs = self._schedule.list_open(provider_id, now)
            return [job for job in jobs if job.starts_at > now]
        start = max(start, now)
        if end is not None and end <= start:
            return []
        return list(self._schedule.list_open(provider_id, start, end))

    def _fits(self, job: Booking, schedule: WeeklySchedule) -> bool:
        timezone = self._business.get_timezone()
        start, end = job.starts_at.astimezone(timezone), job.ends_at.astimezone(timezone)
        return start.date() == end.date() and any(
            period.weekday == Weekday.of(start.date())
            and period.start_time <= start.time()
            and end.time() <= period.end_time
            for period in schedule.working_hours
        )
