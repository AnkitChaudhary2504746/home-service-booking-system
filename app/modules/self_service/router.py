"""HTTP endpoints for customers who manage their own booking."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.database import DbSession
from app.core.rate_limits import SEND_CODE, TOO_MANY_REQUESTS, TRY_CODE, Limits
from app.core.schemas import CONFLICT, ErrorResponse
from app.modules.availability.schemas import AvailableSlots, SlotDay
from app.modules.bookings.router import TIME_UNAVAILABLE
from app.modules.bookings.schemas import BookingConfirmation, BookingReference
from app.modules.self_service.schemas import (
    AccessCodeRequest,
    AccessCodeResponse,
    AccessToken,
    AccessTokenRequest,
    CustomerCancel,
    CustomerReschedule,
)
from app.modules.self_service.service import SelfService

NO_ACCESS = {status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse}}
WRONG_CODE = {status.HTTP_403_FORBIDDEN: {"model": ErrorResponse}}

public_router = APIRouter(prefix="/bookings/{reference}", tags=["Customer: My booking"])

# Adds the "Authorize" button to the API docs. A missing token is handled in the service layer.
bearer = HTTPBearer(
    auto_error=False,
    scheme_name="Booking access token",
    description="The access_token you get in exchange for the emailed code",
)


def get_self_service(db: DbSession) -> SelfService:
    return SelfService(db)


def get_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> str | None:
    return credentials.credentials if credentials else None


MyBooking = Annotated[SelfService, Depends(get_self_service)]
Token = Annotated[str | None, Depends(get_token)]


@public_router.post(
    "/access-code",
    response_model=AccessCodeResponse,
    status_code=status.HTTP_202_ACCEPTED,
    responses=TOO_MANY_REQUESTS,
)
def request_access_code(
    reference: BookingReference, data: AccessCodeRequest, my_booking: MyBooking, limits: Limits
) -> AccessCodeResponse:
    """Step 1: get a code by email. The answer is always the same, even if nothing matches."""
    limits.count(SEND_CODE)
    my_booking.request_code(reference, data.email)
    return AccessCodeResponse(
        detail="If the details match a booking, a code is on its way. "
        "You can ask for another one after a minute."
    )


@public_router.post(
    "/access-token", response_model=AccessToken, responses={**WRONG_CODE, **TOO_MANY_REQUESTS}
)
def exchange_access_code(
    reference: BookingReference, data: AccessTokenRequest, my_booking: MyBooking, limits: Limits
) -> AccessToken:
    """Step 2: swap the code for an access token. Paste it into the Authorize button above."""
    limits.count(TRY_CODE)
    return my_booking.exchange_code(reference, data)


@public_router.get("", response_model=BookingConfirmation, responses=NO_ACCESS)
def get_my_booking(
    reference: BookingReference, my_booking: MyBooking, token: Token
) -> BookingConfirmation:
    return my_booking.get_booking(reference, token)


@public_router.get(
    "/available-slots",
    response_model=AvailableSlots,
    responses={**NO_ACCESS, **CONFLICT},
)
def list_my_slots(
    reference: BookingReference, date: SlotDay, my_booking: MyBooking, token: Token
) -> AvailableSlots:
    """Times on one day to which this booking can move."""
    return my_booking.list_available_slots(reference, token, date)


@public_router.post(
    "/reschedule",
    response_model=BookingConfirmation,
    responses={**NO_ACCESS, **TIME_UNAVAILABLE},
)
def reschedule_my_booking(
    reference: BookingReference, data: CustomerReschedule, my_booking: MyBooking, token: Token
) -> BookingConfirmation:
    return my_booking.reschedule(reference, token, data)


@public_router.post(
    "/cancel", response_model=BookingConfirmation, responses={**NO_ACCESS, **CONFLICT}
)
def cancel_my_booking(
    reference: BookingReference, data: CustomerCancel, my_booking: MyBooking, token: Token
) -> BookingConfirmation:
    return my_booking.cancel(reference, token, data)
