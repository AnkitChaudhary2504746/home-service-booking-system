"""Business rules for customers who log in. Knows nothing about HTTP."""

from datetime import UTC, date, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.access_codes import CODE_VALID_FOR, hash_secret, may_send_code
from app.core.exceptions import ForbiddenError, NotAuthenticatedError, NotFoundError
from app.core.schemas import in_timezone
from app.modules.accounts.models import CustomerLogin
from app.modules.accounts.repository import CustomerLoginRepository
from app.modules.accounts.schemas import (
    Account,
    BookingPeriod,
    CustomerBooking,
    LoginRequest,
    LoginToken,
    Profile,
    ProfileUpdate,
)
from app.modules.availability.schemas import AvailableDays, AvailableSlots
from app.modules.bookings.schemas import BookingConfirmation, BookingCreate
from app.modules.bookings.service import BookingService
from app.modules.business.service import BusinessSettingsService
from app.modules.customers.models import Customer
from app.modules.customers.schemas import CustomerCreate, CustomerUpdate
from app.modules.customers.service import CustomerService
from app.modules.notifications.models import EmailKind
from app.modules.notifications.service import NotificationService
from app.modules.self_service.schemas import CustomerCancel, CustomerReschedule

LOGIN_VALID_FOR = timedelta(days=30)


class AccountService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._logins = CustomerLoginRepository(db)
        self._bookings = BookingService(db)
        self._business = BusinessSettingsService(db)
        self._customers = CustomerService(db)
        self._notifications = NotificationService(db)

    # Logging in

    def request_code(self, email: str) -> None:
        """Email a login code. New customers get one too: the first login creates the account."""
        self._logins.lock_email(email)
        now = datetime.now(UTC)
        if not may_send_code(self._logins.list_since(email, now - timedelta(hours=1)), now):
            return

        login = CustomerLogin(email=email)
        code = login.set_new_code(now)
        self._logins.add(login)
        self._notifications.queue(
            EmailKind.LOGIN_CODE,
            recipient=email,
            values={
                "code": code,
                "valid_minutes": str(CODE_VALID_FOR // timedelta(minutes=1)),
            },
        )
        self._db.commit()

    def log_in(self, data: LoginRequest) -> LoginToken:
        self._logins.lock_email(data.email)
        # Only the newest code counts, so asking for a new one cancels the old one.
        login = self._logins.get_latest(data.email)
        now = datetime.now(UTC)
        token = login.redeem(data.code, now, LOGIN_VALID_FOR) if login else None
        self._db.commit()
        if token is None:
            raise ForbiddenError("The code is wrong or has expired")
        return in_timezone(
            LoginToken(access_token=token, expires_at=now + LOGIN_VALID_FOR),
            self._business.get_timezone(),
        )

    def log_out(self, token: str | None) -> None:
        """The token stops working at once, also if somebody copied it."""
        self._require_login(token).token_expires_at = datetime.now(UTC)
        self._db.commit()

    # The customer's own details

    def get_account(self, token: str | None) -> Account:
        email = self._require_login(token).email
        customer = self._customers.find_by_email(email)
        return Account(email=email, profile=Profile.model_validate(customer) if customer else None)

    def save_profile(self, token: str | None, data: ProfileUpdate) -> Account:
        """Register a new customer, or update one that exists."""
        email = self._require_login(token).email
        details = data.model_dump()
        if customer := self._customers.find_by_email(email):
            saved = self._customers.update_customer(customer.id, CustomerUpdate(**details))
        else:
            saved = self._customers.create_customer(CustomerCreate(email=email, **details))
        return Account(email=email, profile=Profile.model_validate(saved))

    # The customer's own bookings

    def check_mobile_number(self, number: str) -> None:
        self._business.read_mobile_number(number)

    def create_booking(self, token: str | None, data: CustomerBooking) -> BookingConfirmation:
        """Only with a login, so every booking belongs to an email address that was checked.

        The first booking also registers a new customer.
        """
        email = self._require_login(token).email
        return self._bookings.create_booking(BookingCreate(email=email, **data.model_dump()))

    def list_bookings(
        self, token: str | None, period: BookingPeriod, *, limit: int, offset: int
    ) -> tuple[list[BookingConfirmation], int]:
        customer = self._find_customer(token)
        if customer is None:
            return [], 0
        return self._bookings.list_for_customer(
            customer.id, upcoming=period == BookingPeriod.UPCOMING, limit=limit, offset=offset
        )

    def get_booking(self, token: str | None, reference: str) -> BookingConfirmation:
        """A booking of somebody else looks the same as one that does not exist."""
        customer = self._find_customer(token)
        booking = self._bookings.get_booking(reference)
        if customer is None or booking.customer.id != customer.id:
            raise NotFoundError("Booking not found")
        return self._bookings.describe_for_customer(booking)

    def list_available_slots(self, token: str | None, reference: str, day: date) -> AvailableSlots:
        self.get_booking(token, reference)
        return self._bookings.list_available_slots(reference, day)

    def list_available_days(
        self, token: str | None, reference: str, first_day: date | None, limit: int
    ) -> AvailableDays:
        self.get_booking(token, reference)
        return self._bookings.list_available_days(reference, first_day, limit)

    def reschedule(
        self, token: str | None, reference: str, data: CustomerReschedule
    ) -> BookingConfirmation:
        self.get_booking(token, reference)
        return self._bookings.reschedule_by_customer(reference, data.starts_at)

    def cancel(
        self, token: str | None, reference: str, data: CustomerCancel
    ) -> BookingConfirmation:
        self.get_booking(token, reference)
        return self._bookings.cancel_by_customer(reference, data.reason)

    # Helpers

    def _require_login(self, token: str | None) -> CustomerLogin:
        login = self._logins.find_token(hash_secret(token), datetime.now(UTC)) if token else None
        if login is None:
            raise NotAuthenticatedError("Please log in")
        return login

    def _find_customer(self, token: str | None) -> Customer | None:
        return self._customers.find_by_email(self._require_login(token).email)
