"""Business rules for customers who manage their own booking. Knows nothing about HTTP."""

from datetime import UTC, date, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.access_codes import CODE_VALID_FOR, hash_secret, may_send_code
from app.core.exceptions import ForbiddenError, NotAuthenticatedError, NotFoundError
from app.core.schemas import in_timezone
from app.modules.availability.schemas import AvailableSlots
from app.modules.bookings.models import Booking
from app.modules.bookings.schemas import BookingConfirmation
from app.modules.bookings.service import BookingService
from app.modules.business.service import BusinessSettingsService
from app.modules.notifications.models import EmailKind
from app.modules.notifications.service import NotificationService
from app.modules.self_service.models import BookingAccess
from app.modules.self_service.repository import BookingAccessRepository
from app.modules.self_service.schemas import (
    AccessToken,
    AccessTokenRequest,
    CustomerCancel,
    CustomerReschedule,
)

TOKEN_VALID_FOR = timedelta(minutes=30)


class SelfService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._access = BookingAccessRepository(db)
        self._bookings = BookingService(db)
        self._business = BusinessSettingsService(db)
        self._notifications = NotificationService(db)

    # Proving that the booking is yours

    def request_code(self, reference: str, email: str) -> None:
        """Email a code if the details match.

        The caller is never told whether they did. Otherwise, anyone could test which
        Booking IDs and email addresses exist.
        """
        booking = self._find_booking(reference, email)
        if booking is None:
            return
        now = datetime.now(UTC)
        if not may_send_code(self._access.list_since(booking.id, now - timedelta(hours=1)), now):
            return

        access = BookingAccess(booking_id=booking.id)
        code = access.set_new_code(now)
        self._access.add(access)
        self._notifications.queue(
            EmailKind.ACCESS_CODE,
            recipient=booking.customer.email,
            booking_reference=booking.reference,
            values={
                "customer_name": booking.contact_name,
                "booking_id": booking.reference,
                "code": code,
                "valid_minutes": str(CODE_VALID_FOR // timedelta(minutes=1)),
            },
        )
        self._db.commit()

    def exchange_code(self, reference: str, data: AccessTokenRequest) -> AccessToken:
        """Swap a correct code for a token that opens this one booking for a while."""
        booking = self._find_booking(reference, data.email)
        # Only the newest code counts, so asking for a new one cancels the old one.
        access = self._access.get_latest(booking.id) if booking else None
        now = datetime.now(UTC)
        token = access.redeem(data.code, now, TOKEN_VALID_FOR) if access else None
        self._db.commit()
        if token is None:
            raise ForbiddenError("The code is wrong or has expired")
        return in_timezone(
            AccessToken(access_token=token, expires_at=now + TOKEN_VALID_FOR),
            self._business.get_timezone(),
        )

    # Managing the booking

    def get_booking(self, reference: str, token: str | None) -> BookingConfirmation:
        self._require_access(reference, token)
        return self._bookings.describe_for_customer(self._bookings.get_booking(reference))

    def list_available_slots(self, reference: str, token: str | None, day: date) -> AvailableSlots:
        self._require_access(reference, token)
        return self._bookings.list_available_slots(reference, day)

    def reschedule(
        self, reference: str, token: str | None, data: CustomerReschedule
    ) -> BookingConfirmation:
        self._require_access(reference, token)
        return self._bookings.reschedule_by_customer(reference, data.starts_at)

    def cancel(
        self, reference: str, token: str | None, data: CustomerCancel
    ) -> BookingConfirmation:
        self._require_access(reference, token)
        return self._bookings.cancel_by_customer(reference, data.reason)

    # Helpers

    def _find_booking(self, reference: str, email: str) -> Booking | None:
        """The lock makes simultaneous attempts count one after the other."""
        try:
            booking = self._bookings.lock_booking(reference)
        except NotFoundError:
            return None
        return booking if booking.customer.email.lower() == email.lower() else None

    def _require_access(self, reference: str, token: str | None) -> None:
        if not token or not self._access.find_token(
            reference, hash_secret(token), datetime.now(UTC)
        ):
            raise NotAuthenticatedError("Ask for a code first, or ask again if it has expired")
