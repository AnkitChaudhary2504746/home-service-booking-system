"""Shape and validation of the data the availability API receives and returns."""

from datetime import date, datetime, time
from enum import StrEnum
from itertools import pairwise
from typing import Annotated, Self

from fastapi import Query
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.modules.availability.models import Weekday

FIRST_DAY, LAST_DAY = date(2000, 1, 1), date(2100, 12, 31)


def _check_whole_local_minute(value: time) -> time:
    if value.tzinfo is not None:
        raise ValueError("must not include a time zone; the business time zone is used")
    if value.second or value.microsecond:
        raise ValueError("must be a whole minute, such as 09:30")
    return value


def _check_sensible_year(value: datetime) -> datetime:
    if not FIRST_DAY.year <= value.year <= LAST_DAY.year:
        raise ValueError(f"year must be between {FIRST_DAY.year} and {LAST_DAY.year}")
    return value


# One local day, in the address of a request for free times.
SlotDay = Annotated[date, Query(ge=FIRST_DAY, le=LAST_DAY, examples=["2027-01-04"])]
# For the next days with free times.
FromDay = Annotated[
    date | None,
    Query(
        alias="from",
        ge=FIRST_DAY,
        le=LAST_DAY,
        examples=["2027-01-04"],
        description="The first day to look at. Without it, today",
    ),
]
DayLimit = Annotated[int, Query(ge=1, le=100, description="How many days to return at most")]
LocalTime = Annotated[time, AfterValidator(_check_whole_local_minute)]
Moment = Annotated[
    datetime,
    AfterValidator(_check_sensible_year),
    Field(description="Without a time zone, the business time zone is used"),
]


class WorkingPeriod(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    weekday: Weekday
    start_time: LocalTime
    end_time: LocalTime

    @model_validator(mode="after")
    def check_order(self) -> Self:
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time on the same day")
        return self


class WeeklySchedule(BaseModel):
    """The whole week. A day that is not listed is a day off."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "working_hours": [
                    {"weekday": "monday", "start_time": "09:00", "end_time": "13:00"},
                    {"weekday": "monday", "start_time": "14:00", "end_time": "18:00"},
                    {"weekday": "tuesday", "start_time": "09:00", "end_time": "18:00"},
                ]
            }
        },
    )

    working_hours: Annotated[list[WorkingPeriod], Field(max_length=70)]

    @field_validator("working_hours")
    @classmethod
    def sort_and_check_overlaps(cls, periods: list[WorkingPeriod]) -> list[WorkingPeriod]:
        periods = sorted(periods, key=lambda p: (p.weekday.position, p.start_time))
        for earlier, later in pairwise(periods):
            if earlier.weekday == later.weekday and later.start_time <= earlier.end_time:
                raise ValueError(
                    f"{later.weekday.value} has periods that overlap or touch; join them into one"
                )
        return periods


class TimeOffCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "starts_at": "2027-01-04T00:00:00",
                "ends_at": "2027-01-05T00:00:00",
                "reason": "Holiday",
            }
        },
    )

    starts_at: Moment
    ends_at: Moment
    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""


class TimeOffAdmin(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    starts_at: datetime
    ends_at: datetime
    reason: str


class TimeOffListed(TimeOffAdmin):
    open_jobs: list[str] = Field(description="Booking IDs that still need another provider or time")


class HandoverOutcome(StrEnum):
    # A colleague does it at the same time.
    GIVEN = "given"
    # Nobody is free then. The customer got an email and chooses a new time.
    ASKED = "asked"
    # The same, but this email is switched off, so an admin has to tell the customer.
    CALL = "call"
    # No other provider does this service at all, so there is no time to choose from.
    NOBODY = "nobody"


class JobHandover(BaseModel):
    """What happens to a job whose provider cannot come."""

    reference: str
    service: str
    starts_at: datetime
    outcome: HandoverOutcome
    new_provider: str | None = Field(description="Who does it at the same time, if it is given")


class TimeOffCreated(TimeOffAdmin):
    jobs: list[JobHandover]


class Period(BaseModel):
    starts_at: datetime
    ends_at: datetime


class ProviderDay(BaseModel):
    """When one provider works on one day, for the day planner."""

    id: int
    name: str
    has_weekly_hours: bool
    working: list[Period]
    time_off: list[TimeOffAdmin]


class Slot(BaseModel):
    starts_at: datetime
    ends_at: datetime


class AvailableSlots(BaseModel):
    """What customers see. It does not say which provider is free."""

    date: date
    timezone: str
    slots: list[Slot]


class AvailableDay(BaseModel):
    date: date
    free_times: int = Field(description="How many start times a customer can choose from")


class AvailableDays(BaseModel):
    """The next days with free times. Days without any are left out."""

    timezone: str
    days: list[AvailableDay]


class AvailableProvider(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
