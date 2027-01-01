"""HTTP endpoints for availability."""

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.core.database import DbSession
from app.core.schemas import NOT_FOUND, Page, Pagination, PathId
from app.modules.availability.schemas import (
    FIRST_DAY,
    LAST_DAY,
    AvailableDays,
    AvailableProvider,
    AvailableSlots,
    DayLimit,
    FromDay,
    JobHandover,
    Moment,
    ProviderDay,
    TimeOffCreate,
    TimeOffCreated,
    TimeOffListed,
    WeeklySchedule,
)
from app.modules.availability.service import AvailabilityService
from app.modules.bookings.absence import AbsencePlanner
from app.modules.providers.models import Provider

admin_router = APIRouter(prefix="/admin", tags=["Admin: Availability"])
# Part of giving a booking to somebody, so it belongs to bookings and not to providers.
assignment_router = APIRouter(prefix="/admin", tags=["Admin: Availability"])
public_router = APIRouter(tags=["Customer: Availability"])


def get_availability_service(db: DbSession) -> AvailabilityService:
    return AvailabilityService(db)


def get_absence_planner(db: DbSession) -> AbsencePlanner:
    return AbsencePlanner(db)


Availability = Annotated[AvailabilityService, Depends(get_availability_service)]
Planner = Annotated[AbsencePlanner, Depends(get_absence_planner)]


@admin_router.get(
    "/providers/{provider_id}/working-hours", response_model=WeeklySchedule, responses=NOT_FOUND
)
def get_working_hours(provider_id: PathId, availability: Availability) -> WeeklySchedule:
    return availability.get_working_hours(provider_id)


@admin_router.put(
    "/providers/{provider_id}/working-hours", response_model=WeeklySchedule, responses=NOT_FOUND
)
def set_working_hours(
    provider_id: PathId, schedule: WeeklySchedule, planner: Planner
) -> WeeklySchedule:
    """Replace the whole week. Days that are not listed become days off.

    Jobs outside the new hours are handed over, as for time off.
    """
    return planner.set_working_hours(provider_id, schedule)


@admin_router.post(
    "/providers/{provider_id}/working-hours/preview",
    response_model=list[JobHandover],
    responses=NOT_FOUND,
)
def preview_working_hours(
    provider_id: PathId, schedule: WeeklySchedule, planner: Planner
) -> list[JobHandover]:
    """What would happen to the jobs outside these hours? Saves nothing."""
    return planner.preview_working_hours(provider_id, schedule)


@admin_router.post(
    "/providers/{provider_id}/time-off",
    response_model=TimeOffCreated,
    status_code=status.HTTP_201_CREATED,
    responses=NOT_FOUND,
)
def add_time_off(provider_id: PathId, data: TimeOffCreate, planner: Planner) -> TimeOffCreated:
    """Block a period. For a full day, use 00:00 that day until 00:00 the next day.

    Jobs in this time go to a provider who is free at the same time. If nobody is, the customer
    gets an email and chooses a new time. `jobs` says what happened to each one.
    """
    return planner.add_time_off(provider_id, data)


@admin_router.post(
    "/providers/{provider_id}/time-off/preview",
    response_model=list[JobHandover],
    responses=NOT_FOUND,
)
def preview_time_off(
    provider_id: PathId, data: TimeOffCreate, planner: Planner
) -> list[JobHandover]:
    """What would happen to the jobs in this time? Saves nothing."""
    return planner.preview_time_off(provider_id, data)


@admin_router.get(
    "/providers/{provider_id}/time-off", response_model=Page[TimeOffListed], responses=NOT_FOUND
)
def list_time_off(
    provider_id: PathId, availability: Availability, page: Pagination, include_past: bool = False
) -> dict:
    items, total = availability.list_time_off(
        provider_id, include_past=include_past, limit=page.limit, offset=page.offset
    )
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


@admin_router.delete(
    "/providers/{provider_id}/time-off/{time_off_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=NOT_FOUND,
)
def remove_time_off(provider_id: PathId, time_off_id: PathId, planner: Planner) -> None:
    """Customers who were asked for a new time are told that we come as planned."""
    planner.remove_time_off(provider_id, time_off_id)


@admin_router.get("/provider-days", response_model=list[ProviderDay])
def list_provider_days(
    date: Annotated[dt.date, Query(ge=FIRST_DAY, le=LAST_DAY, examples=["2027-01-04"])],
    availability: Availability,
) -> list[ProviderDay]:
    """When each active provider works on one day, and when they are away."""
    return availability.list_provider_days(date)


@assignment_router.get(
    "/services/{service_id}/available-providers",
    response_model=list[AvailableProvider],
    responses=NOT_FOUND,
)
def list_available_providers(
    service_id: PathId, starts_at: Annotated[Moment, Query()], availability: Availability
) -> list[Provider]:
    """Who can do this service at exactly this start time?"""
    return availability.list_available_providers(service_id, starts_at)


@public_router.get(
    "/services/{service_id}/available-slots", response_model=AvailableSlots, responses=NOT_FOUND
)
def list_available_slots(
    service_id: PathId,
    date: Annotated[dt.date, Query(ge=FIRST_DAY, le=LAST_DAY, examples=["2027-01-04"])],
    availability: Availability,
) -> AvailableSlots:
    """Times a customer can choose on one day."""
    return availability.list_available_slots(service_id, date)


@public_router.get(
    "/services/{service_id}/available-days", response_model=AvailableDays, responses=NOT_FOUND
)
def list_available_days(
    service_id: PathId,
    availability: Availability,
    first_day: FromDay = None,
    limit: DayLimit = 10,
) -> AvailableDays:
    """The next days with free times. One request, instead of one for each day."""
    return availability.list_available_days(service_id, first_day, limit)
