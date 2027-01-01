"""Business rules for bookings. Knows nothing about HTTP."""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy.orm import Session

from app.core.database import commit_or_conflict
from app.core.exceptions import ConflictError, NotFoundError
from app.core.schemas import in_timezone
from app.modules.availability.schemas import (
    AvailableDays,
    AvailableSlots,
    HandoverOutcome,
    JobHandover,
)
from app.modules.availability.service import AvailabilityService
from app.modules.availability.slots import TimeRange, to_moment, to_utc
from app.modules.bookings.models import (
    NO_DUPLICATE_INDEX,
    NO_OVERLAP_CONSTRAINT,
    OPEN,
    Booking,
    BookingAction,
    BookingEvent,
    BookingStatus,
)
from app.modules.bookings.repository import BookingRepository
from app.modules.bookings.schedule import BookingSchedule
from app.modules.bookings.schemas import (
    BookingAdmin,
    BookingAssign,
    BookingConfirmation,
    BookingCreate,
    BookingDetail,
    BookingFacts,
    BookingReschedule,
    BookingStatusChange,
)
from app.modules.business.service import BusinessSettingsService
from app.modules.catalog.service import CatalogService
from app.modules.customers.schemas import CustomerCreate
from app.modules.customers.service import CustomerService
from app.modules.notifications.models import EmailKind
from app.modules.notifications.service import NotificationService
from app.modules.providers.models import Provider
from app.modules.providers.service import ProviderService

CONFLICT_MESSAGES = {
    NO_OVERLAP_CONSTRAINT: "This provider already has a booking at this time",
    NO_DUPLICATE_INDEX: "This service is already booked at this time for this customer",
}

NEXT_STATUSES = {
    BookingStatus.PENDING: {
        BookingStatus.CONFIRMED,
        BookingStatus.ASSIGNED,
        BookingStatus.CANCELLED,
    },
    BookingStatus.CONFIRMED: {
        BookingStatus.PENDING,
        BookingStatus.ASSIGNED,
        BookingStatus.IN_PROGRESS,
        BookingStatus.CANCELLED,
    },
    BookingStatus.ASSIGNED: {
        BookingStatus.PENDING,
        BookingStatus.CONFIRMED,
        BookingStatus.IN_PROGRESS,
        BookingStatus.CANCELLED,
    },
    BookingStatus.IN_PROGRESS: {
        BookingStatus.CONFIRMED,
        BookingStatus.ASSIGNED,
        BookingStatus.COMPLETED,
    },
    BookingStatus.COMPLETED: set(),
    BookingStatus.CANCELLED: set(),
}


def long_date(day: date) -> str:
    """Such as "4 January 2027"."""
    return f"{day.day} {day:%B %Y}"


class BookingService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._bookings = BookingRepository(db)
        self._schedule = BookingSchedule(db)
        self._availability = AvailabilityService(db)
        self._business = BusinessSettingsService(db)
        self._catalog = CatalogService(db)
        self._customers = CustomerService(db)
        self._notifications = NotificationService(db)
        self._providers = ProviderService(db)

    def create_booking(self, data: BookingCreate) -> BookingConfirmation:
        mobile_number = self._business.read_mobile_number(data.mobile_number)
        service = self._catalog.get_available_service(data.service_id)
        timezone = self._business.get_timezone()
        starts_at = to_utc(data.starts_at, timezone)

        # Locks the providers, so from here on nobody else can take the same slot.
        provider = self._choose_provider(service.id, service.duration, starts_at)
        customer = self._customers.find_or_add(
            CustomerCreate(
                name=data.name,
                email=data.email,
                mobile_number=mobile_number,
                address=data.address,
            )
        )
        year = datetime.now(timezone).year
        booking = Booking(
            reference=f"BK-{year}-{self._bookings.next_number(year):05d}",
            # The time and the provider are certain, so there is nothing left to wait for.
            status=BookingStatus.CONFIRMED,
            customer=customer,
            service=service,
            provider=provider,
            starts_at=starts_at,
            ends_at=starts_at + service.duration,
            contact_name=data.name,
            contact_mobile_number=mobile_number,
            address=data.address,
            issue_description=data.issue_description,
            price=service.price,
        )
        self._bookings.add(booking)
        self._record(booking, BookingAction.CREATED)
        self._notify(booking, EmailKind.BOOKING_CREATED)
        self._commit()
        return self.describe_for_customer(booking)

    def change_status(
        self, reference: str, data: BookingStatusChange, *, by_customer: bool = False
    ) -> BookingDetail:
        booking = self.lock_booking(reference)
        if data.status not in NEXT_STATUSES[booking.status]:
            raise ConflictError(
                f"A booking that is {booking.status.value} cannot become {data.status.value}"
            )
        if by_customer:
            self._require_notice(booking)
        if data.status in {BookingStatus.IN_PROGRESS, BookingStatus.COMPLETED}:
            self._require_day_of_visit(booking)
        booking.status = data.status
        self._record(booking, BookingAction.STATUS_CHANGED, data.note)
        self._notify_status(booking)
        self._commit()
        return self._describe(booking)

    def reschedule(
        self, reference: str, data: BookingReschedule, *, by_customer: bool = False
    ) -> BookingDetail:
        """Move the booking. Its provider stays the same if they are free at the new time."""
        booking = self.lock_booking(reference)
        self._require_open(booking)
        if by_customer:
            self._require_notice(booking)
        starts_at = to_utc(data.starts_at, self._business.get_timezone())
        if starts_at == booking.starts_at:
            raise ConflictError("The booking is already at this time")

        duration = booking.ends_at - booking.starts_at
        booking.provider = self._choose_provider(
            booking.service_id, duration, starts_at, moving=booking
        )
        booking.starts_at = starts_at
        booking.ends_at = starts_at + duration
        self._record(booking, BookingAction.RESCHEDULED, data.note)
        self._notify(booking, EmailKind.BOOKING_RESCHEDULED)
        self._commit()
        return self._describe(booking)

    def reschedule_by_customer(self, reference: str, starts_at: datetime) -> BookingConfirmation:
        change = BookingReschedule(starts_at=starts_at, note="By the customer")
        return self.describe_for_customer(self.reschedule(reference, change, by_customer=True))

    def cancel_by_customer(self, reference: str, reason: str) -> BookingConfirmation:
        note = f"By the customer: {reason}" if reason else "By the customer"
        change = BookingStatusChange(status=BookingStatus.CANCELLED, note=note)
        return self.describe_for_customer(self.change_status(reference, change, by_customer=True))

    def assign_provider(self, reference: str, data: BookingAssign) -> BookingDetail:
        """Give the booking to a provider chosen by the admin. Its status stays the same."""
        booking = self.lock_booking(reference)
        self._require_open(booking)
        provider = self._providers.lock_provider(data.provider_id)
        if not provider.is_active or booking.service_id not in {s.id for s in provider.services}:
            raise ConflictError("This provider is inactive or does not offer this service")
        period = TimeRange(booking.starts_at, booking.ends_at)
        if not self._availability.is_provider_free(
            provider.id, period, ignore_booking_id=booking.id
        ):
            raise ConflictError("This provider is not free at the time of the booking")

        previous, asked = booking.provider, booking.customer_asked
        booking.provider = provider
        self._record(booking, BookingAction.PROVIDER_CHANGED, data.note)
        if provider is not previous:
            self._notify_new_provider(booking, asked)
        self._commit()
        return self._describe(booking)

    # When the provider cannot come

    def settle(self, reference: str) -> JobHandover | None:
        """Make sure that somebody comes, or that the customer knows about it.

        Gives the job to somebody who is free at the same time. If nobody is, the customer is asked
        to choose a new time. If the provider can come after all, a customer who was asked gets
        the all-clear. Returns None if the provider can do the job.
        """
        booking = self.lock_booking(reference)
        if not booking.needs_new_time:
            if booking.status in OPEN and booking.customer_asked:
                self._record(booking, BookingAction.NEW_TIME_NOT_NEEDED)
                self._notify(booking, EmailKind.BOOKING_TIME_STAYS)
            self._commit()
            return None

        note = f"{booking.provider.name} cannot come at this time"
        asked = booking.customer_asked
        replacement = self._find_replacement(booking, lock=True)
        if replacement:
            outcome = HandoverOutcome.GIVEN
            booking.provider = replacement
            self._record(booking, BookingAction.PROVIDER_CHANGED, note)
            self._notify_new_provider(booking, asked)
        elif not self._availability.can_be_done(booking.service_id):
            outcome = HandoverOutcome.NOBODY
        elif asked:  # Once is enough, however often an admin tries again.
            outcome = HandoverOutcome.ASKED
        elif self._notify(booking, EmailKind.BOOKING_NEW_TIME_NEEDED):
            outcome = HandoverOutcome.ASKED
            self._record(booking, BookingAction.NEW_TIME_REQUESTED, note)
        else:
            outcome = HandoverOutcome.CALL
        self._commit()
        return self._describe_handover(booking, outcome, replacement)

    def preview_handovers(
        self, bookings: Iterable[Booking], *, without: int | None = None
    ) -> list[JobHandover]:
        """What `settle` would do with these jobs, one after the other. Changes nothing.

        `without` is a provider who will not do these services any more.
        """
        handovers = []
        given: dict[int, list[TimeRange]] = defaultdict(list)
        email_works = self._notifications.is_switched_on(EmailKind.BOOKING_NEW_TIME_NEEDED)
        for booking in bookings:
            replacement = self._find_replacement(booking, given=given)
            if replacement:
                outcome = HandoverOutcome.GIVEN
                given[replacement.id].append(TimeRange(booking.starts_at, booking.ends_at))
            elif not self._availability.can_be_done(booking.service_id, without=without):
                outcome = HandoverOutcome.NOBODY
            elif email_works or booking.customer_asked:
                outcome = HandoverOutcome.ASKED
            else:
                outcome = HandoverOutcome.CALL
            handovers.append(self._describe_handover(booking, outcome, replacement))
        return handovers

    def _find_replacement(
        self,
        booking: Booking,
        *,
        lock: bool = False,
        given: Mapping[int, Sequence[TimeRange]] | None = None,
    ) -> Provider | None:
        """`given` holds jobs that a preview has already promised, to share the work fairly."""
        if booking.starts_at <= datetime.now(UTC):
            return None
        period = TimeRange(booking.starts_at, booking.ends_at)
        free = [
            provider
            for provider in self._providers.list_active_for_service(booking.service_id, lock=lock)
            if provider.id != booking.provider_id
            and self._availability.is_provider_free(provider.id, period)
        ]
        return self._choose_least_busy(free, booking.starts_at, given) if free else None

    def _describe_handover(
        self, booking: Booking, outcome: HandoverOutcome, provider: Provider | None
    ) -> JobHandover:
        return in_timezone(
            JobHandover(
                reference=booking.reference,
                service=booking.service.name,
                starts_at=booking.starts_at,
                outcome=outcome,
                new_provider=provider.name if provider else None,
            ),
            self._business.get_timezone(),
        )

    def lock_booking(self, reference: str) -> Booking:
        """Make other changes to this booking wait until the current one is saved."""
        booking = self._bookings.get_for_update(reference)
        if booking is None:
            raise NotFoundError("Booking not found")
        return booking

    def get_booking(self, reference: str) -> BookingDetail:
        booking = self._bookings.get(reference)
        if booking is None:
            raise NotFoundError("Booking not found")
        return self._describe(booking)

    def list_bookings(
        self,
        *,
        status: BookingStatus | None = None,
        customer_id: int | None = None,
        provider_id: int | None = None,
        service_id: int | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        needs_new_time: bool | None = None,
        is_late: bool | None = None,
        search: str | None = None,
        newest_first: bool = False,
        limit: int,
        offset: int,
    ) -> tuple[list[BookingAdmin], int]:
        """`date_from` and `date_to` are local days, and both are included."""
        timezone = self._business.get_timezone()
        day_after = date_to + timedelta(days=1) if date_to else None
        items, total = self._bookings.list(
            status=status,
            customer_id=customer_id,
            provider_id=provider_id,
            service_id=service_id,
            starts_from=to_moment(date_from, time.min, timezone) if date_from else None,
            starts_before=to_moment(day_after, time.min, timezone) if day_after else None,
            needs_new_time=needs_new_time,
            is_late=is_late,
            search=search,
            newest_first=newest_first,
            limit=limit,
            offset=offset,
        )
        return [in_timezone(BookingAdmin.model_validate(item), timezone) for item in items], total

    def list_for_customer(
        self, customer_id: int, *, upcoming: bool, limit: int, offset: int
    ) -> tuple[list[BookingConfirmation], int]:
        """Upcoming visits with the next one first, or all others with the latest one first."""
        items, total = self._bookings.list_for_customer(
            customer_id, upcoming=upcoming, now=datetime.now(UTC), limit=limit, offset=offset
        )
        return [self.describe_for_customer(item) for item in items], total

    def describe_for_customer(self, booking: Booking | BookingDetail) -> BookingConfirmation:
        facts = {name: getattr(booking, name) for name in BookingFacts.model_fields}
        can_change = booking.status in OPEN and not self._is_too_late(booking)
        # Only then is it possible that nobody is left. Otherwise, the provider still does it.
        can_move = can_change and (
            not booking.needs_new_time or self._availability.can_be_done(booking.service.id)
        )
        return in_timezone(
            BookingConfirmation(
                **facts,
                provider_name=None if booking.needs_new_time else booking.provider.name,
                can_change=can_change,
                can_move=can_move,
            ),
            self._business.get_timezone(),
        )

    def list_available_slots(self, reference: str, day: date) -> AvailableSlots:
        """Times to which this booking can move."""
        booking = self._get_open(reference)
        period = TimeRange(booking.starts_at, booking.ends_at)
        return self._availability.list_slots_for_booking(
            booking.id, booking.service_id, period, day
        )

    def list_available_days(
        self, reference: str, first_day: date | None, limit: int
    ) -> AvailableDays:
        """The next days to which this booking can move."""
        booking = self._get_open(reference)
        period = TimeRange(booking.starts_at, booking.ends_at)
        return self._availability.list_days_for_booking(
            booking.id, booking.service_id, period, first_day, limit
        )

    # Helpers

    def _choose_provider(
        self,
        service_id: int,
        duration: timedelta,
        starts_at: datetime,
        moving: Booking | None = None,
    ) -> Provider:
        """Pick a free provider, or refuse and suggest other times."""
        last_day = self._business.get_last_bookable_day()
        if starts_at.astimezone(self._business.get_timezone()).date() > last_day:
            raise ConflictError(f"Visits can be booked until {long_date(last_day)}")
        free = self._availability.find_free_providers(
            service_id,
            duration,
            starts_at,
            lock=True,
            ignore_booking_id=moving.id if moving else None,
        )
        if not free:
            suggestions = self._availability.suggest_times(service_id, duration, starts_at)
            raise ConflictError(
                "This time is not available",
                suggested_times=[suggestion.isoformat() for suggestion in suggestions],
            )
        if moving and moving.provider in free:
            return moving.provider

        return self._choose_least_busy(free, starts_at)

    def _choose_least_busy(
        self,
        free: Sequence[Provider],
        starts_at: datetime,
        given: Mapping[int, Sequence[TimeRange]] | None = None,
    ) -> Provider:
        """Share the work: the provider with the fewest bookings that day goes first."""
        timezone = self._business.get_timezone()
        day = starts_at.astimezone(timezone).date()
        whole_day = TimeRange(
            to_moment(day, time.min, timezone),
            to_moment(day + timedelta(days=1), time.min, timezone),
        )
        booked = self._schedule.count_by_provider(
            [provider.id for provider in free], whole_day.start, whole_day.end
        )

        def jobs_that_day(provider: Provider) -> int:
            promised = (given or {}).get(provider.id, ())
            return booked.get(provider.id, 0) + sum(whole_day.overlaps(job) for job in promised)

        return min(free, key=lambda provider: (jobs_that_day(provider), provider.id))

    def _get_open(self, reference: str) -> Booking:
        booking = self._bookings.get(reference)
        if booking is None:
            raise NotFoundError("Booking not found")
        self._require_open(booking)
        return booking

    @staticmethod
    def _require_open(booking: Booking) -> None:
        if booking.status not in OPEN:
            raise ConflictError(f"A booking that is {booking.status.value} cannot be changed")

    def _require_day_of_visit(self, booking: Booking) -> None:
        """Nobody can have done a job that is still to come."""
        day = booking.starts_at.astimezone(self._business.get_timezone()).date()
        if day > self._business.get_today():
            raise ConflictError(
                f"This visit is on {long_date(day)}, so it cannot be started or completed yet. "
                "If the provider comes earlier, move the booking first."
            )

    def _is_too_late(self, booking: Booking | BookingDetail) -> bool:
        """Customers must change a visit some time before it starts. Admins always can."""
        if booking.needs_new_time:
            return False  # We are the ones who cannot come.
        minutes = self._business.get_settings().customer_change_notice_minutes
        return booking.starts_at - datetime.now(UTC) < timedelta(minutes=minutes)

    def _require_notice(self, booking: Booking) -> None:
        if self._is_too_late(booking):
            minutes = self._business.get_settings().customer_change_notice_minutes
            raise ConflictError(
                f"Changes are possible until {minutes} minutes before the booking starts. "
                "Please contact us."
            )

    @staticmethod
    def _record(booking: Booking, action: BookingAction, note: str = "") -> None:
        booking.history.append(
            BookingEvent(
                action=action,
                status=booking.status,
                starts_at=booking.starts_at,
                provider=booking.provider,
                note=note,
            )
        )

    def _notify_status(self, booking: Booking) -> None:
        cancelled = booking.status == BookingStatus.CANCELLED
        self._notify(
            booking,
            EmailKind.BOOKING_CANCELLED if cancelled else EmailKind.BOOKING_STATUS_CHANGED,
        )

    def _notify_new_provider(self, booking: Booking, asked: bool) -> None:
        """The customer knows a name, so nobody else may stand at the door without a word."""
        self._notify(
            booking,
            # They were asked for a new time, so the time is the bigger news.
            EmailKind.BOOKING_TIME_STAYS if asked else EmailKind.BOOKING_PROVIDER_CHANGED,
        )

    def _notify(self, booking: Booking, kind: EmailKind) -> bool:
        """Put an email in the outbox. It is saved, or undone, together with the booking.

        Returns False if this kind of email is switched off.
        """
        # Reading the template must not push the unfinished booking to the database yet:
        # conflicts are handled in _commit().
        with self._db.no_autoflush:
            starts_at = booking.starts_at.astimezone(self._business.get_timezone())
            return self._notifications.queue(
                kind,
                recipient=booking.customer.email,
                booking_reference=booking.reference,
                values={
                    "customer_name": booking.contact_name,
                    "booking_id": booking.reference,
                    "service": booking.service.name,
                    "provider": booking.provider.name,
                    "date": f"{starts_at:%A}, {long_date(starts_at)}",
                    "time": f"{starts_at:%I:%M %p}".lstrip("0"),
                    "address": booking.address,
                    "price": str(booking.price),
                    "currency": self._business.get_settings().currency,
                    "status": booking.status.value.replace("_", " "),
                },
            )

    def _describe(self, booking: Booking) -> BookingDetail:
        return in_timezone(BookingDetail.model_validate(booking), self._business.get_timezone())

    def _commit(self) -> None:
        commit_or_conflict(self._db, CONFLICT_MESSAGES)
