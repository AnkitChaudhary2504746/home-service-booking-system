"""HTTP endpoints for bookings."""

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.core.database import DbSession
from app.core.rate_limits import BOOK, TOO_MANY_REQUESTS, Limits
from app.core.schemas import CONFLICT, NOT_FOUND, Page, Pagination, QueryId
from app.modules.availability.schemas import FIRST_DAY, LAST_DAY, AvailableSlots, SlotDay
from app.modules.bookings.models import BookingStatus
from app.modules.bookings.schemas import (
    BookingAdmin,
    BookingAssign,
    BookingConfirmation,
    BookingCreate,
    BookingDetail,
    BookingReference,
    BookingReschedule,
    BookingStatusChange,
    TimeUnavailableResponse,
)
from app.modules.bookings.service import BookingService

TIME_UNAVAILABLE = {status.HTTP_409_CONFLICT: {"model": TimeUnavailableResponse}}
LocalDay = Annotated[dt.date | None, Query(ge=FIRST_DAY, le=LAST_DAY)]

admin_router = APIRouter(prefix="/admin/bookings", tags=["Admin: Bookings"])
# Only the booking form is open to everyone. Booking IDs are easy to guess, so viewing and
# changing a booking needs verification: see the self_service module.
public_router = APIRouter(prefix="/bookings", tags=["Customer: Bookings"])


def get_booking_service(db: DbSession) -> BookingService:
    return BookingService(db)


Bookings = Annotated[BookingService, Depends(get_booking_service)]


@public_router.post(
    "",
    response_model=BookingConfirmation,
    status_code=status.HTTP_201_CREATED,
    responses={**NOT_FOUND, **TIME_UNAVAILABLE, **TOO_MANY_REQUESTS},
)
def create_booking(data: BookingCreate, bookings: Bookings, limits: Limits) -> BookingConfirmation:
    """The booking form. If the time is taken, the answer suggests other times."""
    limits.count(BOOK)
    return bookings.create_booking(data)


@admin_router.post(
    "",
    response_model=BookingConfirmation,
    status_code=status.HTTP_201_CREATED,
    responses={**NOT_FOUND, **TIME_UNAVAILABLE},
)
def create_booking_for_customer(data: BookingCreate, bookings: Bookings) -> BookingConfirmation:
    """For a customer on the phone. The same rules, but no limit: a whole team can share one
    address."""
    return bookings.create_booking(data)


@admin_router.get("", response_model=Page[BookingAdmin])
def list_bookings(
    bookings: Bookings,
    page: Pagination,
    status: BookingStatus | None = None,
    customer_id: QueryId | None = None,
    provider_id: QueryId | None = None,
    service_id: QueryId | None = None,
    date_from: LocalDay = None,
    date_to: LocalDay = None,
    needs_new_time: bool | None = None,
    is_late: bool | None = None,
    search: Annotated[
        str | None, Query(max_length=100, description="Part of the Booking ID or contact name")
    ] = None,
    newest_first: Annotated[bool, Query(description="Latest start time first")] = False,
) -> dict:
    items, total = bookings.list_bookings(
        status=status,
        customer_id=customer_id,
        provider_id=provider_id,
        service_id=service_id,
        date_from=date_from,
        date_to=date_to,
        needs_new_time=needs_new_time,
        is_late=is_late,
        search=search,
        newest_first=newest_first,
        limit=page.limit,
        offset=page.offset,
    )
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


@admin_router.get(
    "/{reference}/available-slots",
    response_model=AvailableSlots,
    responses={**NOT_FOUND, **CONFLICT},
)
def list_slots(reference: BookingReference, date: SlotDay, bookings: Bookings) -> AvailableSlots:
    """Times on one day to which this booking can move."""
    return bookings.list_available_slots(reference, date)


@admin_router.get("/{reference}", response_model=BookingDetail, responses=NOT_FOUND)
def get_booking(reference: BookingReference, bookings: Bookings) -> BookingDetail:
    """One booking with its full history."""
    return bookings.get_booking(reference)


@admin_router.post(
    "/{reference}/status", response_model=BookingDetail, responses={**NOT_FOUND, **CONFLICT}
)
def change_status(
    reference: BookingReference, data: BookingStatusChange, bookings: Bookings
) -> BookingDetail:
    """Move the booking to its next status. Use `cancelled` to cancel it."""
    return bookings.change_status(reference, data)


@admin_router.post(
    "/{reference}/reschedule",
    response_model=BookingDetail,
    responses={**NOT_FOUND, **TIME_UNAVAILABLE},
)
def reschedule_booking(
    reference: BookingReference, data: BookingReschedule, bookings: Bookings
) -> BookingDetail:
    """Move the booking. Another provider takes over if the current one is not free."""
    return bookings.reschedule(reference, data)


@admin_router.post(
    "/{reference}/assign", response_model=BookingDetail, responses={**NOT_FOUND, **CONFLICT}
)
def assign_provider(
    reference: BookingReference, data: BookingAssign, bookings: Bookings
) -> BookingDetail:
    """Give the booking to another provider at the same time."""
    return bookings.assign_provider(reference, data)
