"""Business rules for customers who manage their own booking. Knows nothing about HTTP."""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, NotAuthenticatedError, NotFoundError
from app.core.schemas import in_timezone
from app.modules.bookings.models import Booking, BookingStatus
from app.modules.bookings.schemas import (
    BookingConfirmation,
    BookingDetail,
    BookingReschedule,
    BookingStatusChange,
)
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

CODE_VALID_FOR = timedelta(minutes=10)
TOKEN_VALID_FOR = timedelta(minutes=30)
MAX_FAILED_ATTEMPTS = 5
WAIT_BETWEEN_CODES = timedelta(minutes=1)
MAX_CODES_PER_HOUR = 5


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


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
        recent = self._access.list_since(booking.id, now - timedelta(hours=1))
        if len(recent) >= MAX_CODES_PER_HOUR:
            return
        if recent and recent[0].created_at > now - WAIT_BETWEEN_CODES:
            return

        code = f"{secrets.randbelow(1_000_000):06d}"
        self._access.add(
            BookingAccess(
                booking_id=booking.id,
                created_at=now,
                code_hash=_hash(code),
                code_expires_at=now + CODE_VALID_FOR,
            )
        )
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
        usable = (
            access is not None
            and access.token_hash is None
            and access.code_expires_at > now
            and access.failed_attempts < MAX_FAILED_ATTEMPTS
        )
        if not usable or not hmac.compare_digest(access.code_hash, _hash(data.code)):
            if usable:
                access.failed_attempts += 1
                self._db.commit()
            raise ForbiddenError("The code is wrong or has expired")

        token = secrets.token_urlsafe(32)
        access.token_hash = _hash(token)
        access.token_expires_at = now + TOKEN_VALID_FOR
        self._db.commit()
        return in_timezone(
            AccessToken(access_token=token, expires_at=now + TOKEN_VALID_FOR),
            self._business.get_timezone(),
        )

    # Managing the booking

    def get_booking(self, reference: str, token: str | None) -> BookingConfirmation:
        self._require_access(reference, token)
        return self._customer_view(self._bookings.get_booking(reference))

    def reschedule(
        self, reference: str, token: str | None, data: CustomerReschedule
    ) -> BookingConfirmation:
        self._require_access(reference, token)
        change = BookingReschedule(starts_at=data.starts_at, note="By the customer")
        return self._customer_view(self._bookings.reschedule(reference, change, by_customer=True))

    def cancel(
        self, reference: str, token: str | None, data: CustomerCancel
    ) -> BookingConfirmation:
        self._require_access(reference, token)
        note = f"By the customer: {data.reason}" if data.reason else "By the customer"
        change = BookingStatusChange(status=BookingStatus.CANCELLED, note=note)
        return self._customer_view(
            self._bookings.change_status(reference, change, by_customer=True)
        )

    # Helpers

    def _find_booking(self, reference: str, email: str) -> Booking | None:
        """The lock makes simultaneous attempts count one after the other."""
        try:
            booking = self._bookings.lock_booking(reference)
        except NotFoundError:
            return None
        return booking if booking.customer.email.lower() == email.lower() else None

    def _require_access(self, reference: str, token: str | None) -> None:
        if not token or not self._access.find_token(reference, _hash(token), datetime.now(UTC)):
            raise NotAuthenticatedError("Ask for a code first, or ask again if it has expired")

    @staticmethod
    def _customer_view(booking: BookingDetail) -> BookingConfirmation:
        """Leave out the provider and the history, which contains internal notes."""
        return BookingConfirmation(
            **booking.model_dump(include=set(BookingConfirmation.model_fields))
        )
