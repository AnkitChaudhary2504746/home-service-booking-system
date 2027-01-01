"""HTTP endpoints for customers who log in: their details and all their bookings."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.database import DbSession
from app.core.rate_limits import BOOK, SEND_CODE, TOO_MANY_REQUESTS, TRY_CODE, Limits
from app.core.schemas import CONFLICT, NOT_FOUND, ErrorResponse, Page, Pagination
from app.modules.accounts.schemas import (
    Account,
    BookingPeriod,
    CustomerBooking,
    LoginCodeRequest,
    LoginCodeResponse,
    LoginRequest,
    LoginToken,
    ProfileUpdate,
)
from app.modules.accounts.service import AccountService
from app.modules.availability.schemas import (
    AvailableDays,
    AvailableSlots,
    DayLimit,
    FromDay,
    SlotDay,
)
from app.modules.bookings.router import TIME_UNAVAILABLE
from app.modules.bookings.schemas import BookingConfirmation, BookingReference
from app.modules.self_service.schemas import CustomerCancel, CustomerReschedule

LOGIN_REQUIRED = {status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse}}
WRONG_CODE = {status.HTTP_403_FORBIDDEN: {"model": ErrorResponse}}

public_router = APIRouter(prefix="/me", tags=["Customer: My account"])

# Adds the "Authorize" button to the API docs. A missing token is handled in the service layer.
bearer = HTTPBearer(
    auto_error=False,
    scheme_name="Customer login",
    description="The access_token you get from POST /me/login",
)


def get_account_service(db: DbSession) -> AccountService:
    return AccountService(db)


def get_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> str | None:
    return credentials.credentials if credentials else None


Accounts = Annotated[AccountService, Depends(get_account_service)]
Token = Annotated[str | None, Depends(get_token)]


@public_router.post(
    "/login-code",
    response_model=LoginCodeResponse,
    status_code=status.HTTP_202_ACCEPTED,
    responses=TOO_MANY_REQUESTS,
)
def request_login_code(
    data: LoginCodeRequest, accounts: Accounts, limits: Limits
) -> LoginCodeResponse:
    """Step 1: get a code by email. New customers use this too; there is no password."""
    limits.count(SEND_CODE)
    accounts.request_code(data.email)
    return LoginCodeResponse(
        detail="A code is on its way. You can ask for another one after a minute."
    )


@public_router.post(
    "/login", response_model=LoginToken, responses={**WRONG_CODE, **TOO_MANY_REQUESTS}
)
def log_in(data: LoginRequest, accounts: Accounts, limits: Limits) -> LoginToken:
    """Step 2: swap the code for an access token. Paste it into the Authorize button above."""
    limits.count(TRY_CODE)
    return accounts.log_in(data)


@public_router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, responses=LOGIN_REQUIRED)
def log_out(accounts: Accounts, token: Token) -> None:
    accounts.log_out(token)


@public_router.get("", response_model=Account, responses=LOGIN_REQUIRED)
def get_account(accounts: Accounts, token: Token) -> Account:
    """`profile` is null for somebody who is new and has not filled in their details."""
    return accounts.get_account(token)


@public_router.put("/profile", response_model=Account, responses={**LOGIN_REQUIRED, **CONFLICT})
def save_profile(data: ProfileUpdate, accounts: Accounts, token: Token) -> Account:
    """Register, or change your details. Bookings that exist keep the details they have."""
    return accounts.save_profile(token, data)


@public_router.post(
    "/bookings",
    response_model=BookingConfirmation,
    status_code=status.HTTP_201_CREATED,
    responses={**LOGIN_REQUIRED, **NOT_FOUND, **TIME_UNAVAILABLE, **TOO_MANY_REQUESTS},
)
def create_my_booking(
    data: CustomerBooking, accounts: Accounts, token: Token, limits: Limits
) -> BookingConfirmation:
    """The booking form. If the time is taken, the answer suggests other times."""
    accounts.check_mobile_number(data.mobile_number)  # A typing mistake does not count.
    limits.count(BOOK)
    return accounts.create_booking(token, data)


@public_router.get("/bookings", response_model=Page[BookingConfirmation], responses=LOGIN_REQUIRED)
def list_my_bookings(
    accounts: Accounts,
    token: Token,
    page: Pagination,
    period: Annotated[
        BookingPeriod, Query(description="Visits still to come, or finished and cancelled ones")
    ] = BookingPeriod.UPCOMING,
) -> dict:
    items, total = accounts.list_bookings(token, period, limit=page.limit, offset=page.offset)
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


@public_router.get(
    "/bookings/{reference}",
    response_model=BookingConfirmation,
    responses={**LOGIN_REQUIRED, **NOT_FOUND},
)
def get_my_booking(
    reference: BookingReference, accounts: Accounts, token: Token
) -> BookingConfirmation:
    return accounts.get_booking(token, reference)


@public_router.get(
    "/bookings/{reference}/available-slots",
    response_model=AvailableSlots,
    responses={**LOGIN_REQUIRED, **NOT_FOUND, **CONFLICT},
)
def list_my_slots(
    reference: BookingReference, date: SlotDay, accounts: Accounts, token: Token
) -> AvailableSlots:
    """Times on one day to which this booking can move."""
    return accounts.list_available_slots(token, reference, date)


@public_router.get(
    "/bookings/{reference}/available-days",
    response_model=AvailableDays,
    responses={**LOGIN_REQUIRED, **NOT_FOUND, **CONFLICT},
)
def list_my_days(
    reference: BookingReference,
    accounts: Accounts,
    token: Token,
    first_day: FromDay = None,
    limit: DayLimit = 10,
) -> AvailableDays:
    """The next days to which this booking can move."""
    return accounts.list_available_days(token, reference, first_day, limit)


@public_router.post(
    "/bookings/{reference}/reschedule",
    response_model=BookingConfirmation,
    responses={**LOGIN_REQUIRED, **NOT_FOUND, **TIME_UNAVAILABLE},
)
def reschedule_my_booking(
    reference: BookingReference, data: CustomerReschedule, accounts: Accounts, token: Token
) -> BookingConfirmation:
    return accounts.reschedule(token, reference, data)


@public_router.post(
    "/bookings/{reference}/cancel",
    response_model=BookingConfirmation,
    responses={**LOGIN_REQUIRED, **NOT_FOUND, **CONFLICT},
)
def cancel_my_booking(
    reference: BookingReference, data: CustomerCancel, accounts: Accounts, token: Token
) -> BookingConfirmation:
    return accounts.cancel(token, reference, data)
