"""Business rules for availability. Knows nothing about HTTP."""

from collections import defaultdict
from collections.abc import Collection
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy.orm import Session

from app.core.exceptions import InvalidInputError, NotFoundError
from app.core.schemas import in_timezone
from app.modules.availability.models import TimeOff, Weekday, WorkingHours
from app.modules.availability.repository import AvailabilityRepository
from app.modules.availability.schemas import (
    AvailableSlots,
    Period,
    ProviderDay,
    Slot,
    TimeOffAdmin,
    TimeOffCreate,
    TimeOffListed,
    WeeklySchedule,
)
from app.modules.availability.slots import (
    TimeRange,
    find_free_slots,
    is_free,
    to_moment,
    to_utc,
)
from app.modules.bookings.schedule import BookingSchedule
from app.modules.business.service import BusinessSettingsService
from app.modules.catalog.service import CatalogService
from app.modules.providers.models import Provider
from app.modules.providers.service import ProviderService

# How far to look, and how many times to offer, when the requested time is taken.
SUGGESTION_DAYS = 7
SUGGESTION_COUNT = 5


class AvailabilityService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._availability = AvailabilityRepository(db)
        self._bookings = BookingSchedule(db)
        self._business = BusinessSettingsService(db)
        self._catalog = CatalogService(db)
        self._providers = ProviderService(db)

    # Weekly working hours

    def get_working_hours(self, provider_id: int) -> WeeklySchedule:
        self._providers.get_provider(provider_id)
        return WeeklySchedule.model_validate(
            {"working_hours": self._availability.list_working_hours(provider_id)}
        )

    def set_working_hours(self, provider_id: int, schedule: WeeklySchedule) -> WeeklySchedule:
        # Without the lock, two simultaneous changes could leave a mix of both schedules.
        self._providers.lock_provider(provider_id)
        self._availability.replace_working_hours(
            provider_id,
            [
                WorkingHours(provider_id=provider_id, **period.model_dump())
                for period in schedule.working_hours
            ],
        )
        self._db.commit()
        return schedule

    # Time off

    def add_time_off(self, provider_id: int, data: TimeOffCreate) -> TimeOffAdmin:
        """Only blocks the time. `AbsencePlanner` also takes care of the jobs in it."""
        # A booking that is being saved right now goes first, so that it is not overlooked.
        self._providers.lock_provider(provider_id)
        period = self.to_period(data)
        time_off = TimeOff(
            provider_id=provider_id,
            starts_at=period.start,
            ends_at=period.end,
            reason=data.reason,
        )
        self._availability.add_time_off(time_off)
        self._db.commit()
        return in_timezone(TimeOffAdmin.model_validate(time_off), self._business.get_timezone())

    def get_time_off(self, provider_id: int, time_off_id: int) -> TimeOff:
        time_off = self._availability.get_time_off(provider_id, time_off_id)
        if time_off is None:
            raise NotFoundError("Time off not found")
        return time_off

    def to_period(self, data: TimeOffCreate) -> TimeRange:
        timezone = self._business.get_timezone()
        period = TimeRange(to_utc(data.starts_at, timezone), to_utc(data.ends_at, timezone))
        if period.end <= period.start:
            raise InvalidInputError("ends_at must be after starts_at")
        return period

    def list_time_off(
        self, provider_id: int, *, include_past: bool, limit: int, offset: int
    ) -> tuple[list[TimeOffListed], int]:
        self._providers.get_provider(provider_id)
        items, total = self._availability.list_time_off(
            provider_id,
            ends_after=None if include_past else datetime.now(UTC),
            limit=limit,
            offset=offset,
        )
        timezone = self._business.get_timezone()
        return [
            in_timezone(
                TimeOffListed(
                    **TimeOffAdmin.model_validate(item).model_dump(),
                    open_jobs=[
                        job.reference
                        for job in self._bookings.list_open(
                            provider_id, item.starts_at, item.ends_at
                        )
                    ],
                ),
                timezone,
            )
            for item in items
        ], total

    def remove_time_off(self, provider_id: int, time_off_id: int) -> None:
        self._availability.delete_time_off(self.get_time_off(provider_id, time_off_id))
        self._db.commit()

    # Day planner

    def list_provider_days(self, day: date) -> list[ProviderDay]:
        """Working periods and time off of every active provider on one local day."""
        providers = self._providers.list_active()
        provider_ids = [provider.id for provider in providers]
        timezone = self._business.get_timezone()
        scheduled = self._availability.find_with_working_hours(provider_ids)
        working = self._load_working_periods(provider_ids, day)
        time_off = defaultdict(list)
        for item in self._availability.list_time_off_between(provider_ids, *self._day_limits(day)):
            time_off[item.provider_id].append(TimeOffAdmin.model_validate(item))
        return [
            in_timezone(
                ProviderDay(
                    id=provider.id,
                    name=provider.name,
                    has_weekly_hours=provider.id in scheduled,
                    working=[
                        Period(starts_at=p.start, ends_at=p.end) for p in working[provider.id]
                    ],
                    time_off=sorted(time_off[provider.id], key=lambda item: item.starts_at),
                ),
                timezone,
            )
            for provider in providers
        ]

    # Free slots

    def list_available_slots(self, service_id: int, day: date) -> AvailableSlots:
        """Start times when at least one provider is free, for customers."""
        service = self._catalog.get_available_service(service_id)
        return self._describe_slots(
            day, self._slots_of_any_provider(service_id, service.duration, day)
        )

    def list_slots_for_booking(
        self, booking_id: int, service_id: int, period: TimeRange, day: date
    ) -> AvailableSlots:
        """Other times for an existing booking.

        It keeps its length, even if the service takes longer today, and it can be moved even if
        the service is no longer offered. Its own time does not count as taken.
        """
        slots = self._slots_of_any_provider(
            service_id, period.end - period.start, day, ignore_booking_id=booking_id
        )
        return self._describe_slots(day, [slot for slot in slots if slot.start != period.start])

    def can_be_done(self, service_id: int, *, without: int | None = None) -> bool:
        """Does anybody with weekly hours do this service? `without` leaves one provider out."""
        providers = self._providers.list_active_for_service(service_id)
        others = [provider.id for provider in providers if provider.id != without]
        return bool(self._availability.find_with_working_hours(others))

    def _describe_slots(self, day: date, slots: Collection[TimeRange]) -> AvailableSlots:
        timezone = self._business.get_timezone()
        return in_timezone(
            AvailableSlots(
                date=day,
                timezone=timezone.key,
                slots=[Slot(starts_at=slot.start, ends_at=slot.end) for slot in slots],
            ),
            timezone,
        )

    def list_available_providers(self, service_id: int, starts_at: datetime) -> list[Provider]:
        """Providers who can do the service at exactly this time, for admins."""
        service = self._catalog.get_available_service(service_id)
        starts_at = to_utc(starts_at, self._business.get_timezone())
        free = self.find_free_providers(service_id, service.duration, starts_at)
        return sorted(free, key=lambda provider: provider.name.lower())

    def find_free_providers(
        self,
        service_id: int,
        duration: timedelta,
        starts_at: datetime,
        *,
        lock: bool = False,
        ignore_booking_id: int | None = None,
    ) -> list[Provider]:
        """Providers with a free slot at exactly this start time.

        Use `lock` when a booking will be saved next, so that the answer stays true.
        Use `ignore_booking_id` when moving a booking: it must not block itself.
        """
        providers = self._providers.list_active_for_service(service_id, lock=lock)
        free = self._free_slots(
            [provider.id for provider in providers],
            duration,
            self._local_day(starts_at),
            ignore_booking_id,
        )
        return [
            provider
            for provider in providers
            if any(slot.start == starts_at for slot in free[provider.id])
        ]

    def is_provider_free(
        self, provider_id: int, period: TimeRange, *, ignore_booking_id: int | None = None
    ) -> bool:
        """Can the provider take on an existing booking? Its start may be off today's slot grid."""
        working, busy = self._load_day(
            [provider_id], self._local_day(period.start), ignore_booking_id
        )
        return is_free(period, working[provider_id], busy[provider_id])

    def suggest_times(
        self, service_id: int, duration: timedelta, wanted: datetime
    ) -> list[datetime]:
        """The free start times closest to the wanted one, from the first day that has any."""
        timezone = self._business.get_timezone()
        first_day = max(self._local_day(wanted), self._local_day(datetime.now(UTC)))
        for offset in range(SUGGESTION_DAYS + 1):
            day = first_day + timedelta(days=offset)
            slots = self._slots_of_any_provider(service_id, duration, day)
            if slots:
                starts = sorted((slot.start for slot in slots), key=lambda s: abs(s - wanted))
                return [s.astimezone(timezone) for s in sorted(starts[:SUGGESTION_COUNT])]
        return []

    def _slots_of_any_provider(
        self,
        service_id: int,
        duration: timedelta,
        day: date,
        ignore_booking_id: int | None = None,
    ) -> list[TimeRange]:
        """Two providers free at the same time are one slot for the customer.

        No day after the last bookable one has free times, whoever asks.
        """
        if day > self._business.get_last_bookable_day():
            return []
        provider_ids = [p.id for p in self._providers.list_active_for_service(service_id)]
        free = self._free_slots(provider_ids, duration, day, ignore_booking_id)
        unique = {slot for slots in free.values() for slot in slots}
        return sorted(unique, key=lambda slot: slot.start)

    def _free_slots(
        self,
        provider_ids: list[int],
        duration: timedelta,
        day: date,
        ignore_booking_id: int | None = None,
    ) -> dict[int, list[TimeRange]]:
        """Free slots on one local day for each provider."""
        working, busy = self._load_day(provider_ids, day, ignore_booking_id)
        interval = timedelta(minutes=self._business.get_settings().slot_interval_minutes)
        now = datetime.now(UTC)
        return {
            provider_id: find_free_slots(
                working_periods=working[provider_id],
                busy=busy[provider_id],
                duration=duration,
                interval=interval,
                not_before=now,
            )
            for provider_id in provider_ids
        }

    def _load_day(
        self, provider_ids: list[int], day: date, ignore_booking_id: int | None
    ) -> tuple[dict[int, list[TimeRange]], dict[int, list[TimeRange]]]:
        """Working periods and busy times (time off and bookings) for each provider."""
        working = self._load_working_periods(provider_ids, day)
        day_start, day_end = self._day_limits(day)
        busy = defaultdict(list)
        for item in [
            *self._availability.list_time_off_between(provider_ids, day_start, day_end),
            *self._bookings.list_between(
                provider_ids, day_start, day_end, ignore_booking_id=ignore_booking_id
            ),
        ]:
            busy[item.provider_id].append(TimeRange(item.starts_at, item.ends_at))
        return working, busy

    def _load_working_periods(
        self, provider_ids: Collection[int], day: date
    ) -> dict[int, list[TimeRange]]:
        timezone = self._business.get_timezone()
        working = defaultdict(list)
        for hours in self._availability.list_working_hours_on(provider_ids, Weekday.of(day)):
            working[hours.provider_id].append(
                TimeRange(
                    to_moment(day, hours.start_time, timezone),
                    to_moment(day, hours.end_time, timezone),
                )
            )
        return working

    def _day_limits(self, day: date) -> tuple[datetime, datetime]:
        timezone = self._business.get_timezone()
        return (
            to_moment(day, time.min, timezone),
            to_moment(day + timedelta(days=1), time.min, timezone),
        )

    def _local_day(self, moment: datetime) -> date:
        return moment.astimezone(self._business.get_timezone()).date()
