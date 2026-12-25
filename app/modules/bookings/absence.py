"""Providers who cannot come, because of time off or a deactivation, together with their jobs.

Separate from the rules for providers and availability: those must not know about changing
bookings, because the booking rules already depend on them.
"""

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.modules.availability.schemas import JobHandover, TimeOffCreate, TimeOffCreated
from app.modules.availability.service import AvailabilityService
from app.modules.bookings.schedule import BookingSchedule
from app.modules.bookings.service import BookingService
from app.modules.providers.models import Provider
from app.modules.providers.schemas import ProviderUpdate
from app.modules.providers.service import ProviderService


class AbsencePlanner:
    def __init__(self, db: Session) -> None:
        self._availability = AvailabilityService(db)
        self._bookings = BookingService(db)
        self._providers = ProviderService(db)
        self._schedule = BookingSchedule(db)

    # The provider is away for a while

    def preview_time_off(self, provider_id: int, data: TimeOffCreate) -> list[JobHandover]:
        """What would happen to the jobs in this time? Changes nothing."""
        self._providers.get_provider(provider_id)
        period = self._availability.to_period(data)
        jobs = self._list_jobs(provider_id, period.start, period.end)
        return self._bookings.preview_handovers(jobs)

    def add_time_off(self, provider_id: int, data: TimeOffCreate) -> TimeOffCreated:
        time_off = self._availability.add_time_off(provider_id, data)
        # From here on, nobody can book this time. Each job is saved on its own, and one that
        # could not be solved stays marked, so an interruption loses nothing.
        jobs = self._hand_over(self._list_jobs(provider_id, time_off.starts_at, time_off.ends_at))
        return TimeOffCreated(**time_off.model_dump(), jobs=jobs)

    # The provider stops

    def preview_deactivation(self, provider_id: int) -> list[JobHandover]:
        """What would happen to all jobs of this provider? Changes nothing."""
        self._providers.get_provider(provider_id)
        now = datetime.now(UTC)
        jobs = self._bookings.preview_handovers(self._list_jobs(provider_id))
        return [job for job in jobs if job.starts_at > now]

    def update_provider(self, provider_id: int, data: ProviderUpdate) -> Provider:
        provider = self._providers.update_provider(provider_id, data)
        if data.is_active is False:
            self.solve(provider_id)
        return provider

    # Both

    def solve(self, provider_id: int) -> list[JobHandover]:
        """Look for somebody else for every job that this provider cannot do."""
        self._providers.get_provider(provider_id)
        return self._hand_over(self._list_jobs(provider_id))

    def _hand_over(self, references: list[str]) -> list[JobHandover]:
        handovers = [self._bookings.hand_over(reference) for reference in references]
        return [handover for handover in handovers if handover]

    def _list_jobs(
        self, provider_id: int, start: datetime | None = None, end: datetime | None = None
    ) -> list[str]:
        """Without visits from the past: nobody should get an email about last week."""
        now = datetime.now(UTC)
        start = max(start or now, now)
        if end is not None and end <= start:
            return []
        return self._schedule.list_open_references(provider_id, start, end)
