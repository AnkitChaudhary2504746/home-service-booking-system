"""Shape and validation of the business settings."""

from datetime import datetime
from typing import Annotated
from zoneinfo import available_timezones

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    validate_email,
)

from app.core.schemas import PartialUpdate, normalize_phone_number


def _check_timezone(value: str) -> str:
    if value not in available_timezones():
        raise ValueError("must be a time zone name such as Asia/Kolkata")
    return value


def _check_phone(value: str) -> str:
    """Kept as typed, because spaces make it easier to read. Can also be a landline."""
    if value and not 7 <= len(normalize_phone_number(value).lstrip("+")) <= 15:
        raise ValueError("must contain 7 to 15 digits")
    return value


def _check_email(value: str) -> str:
    return validate_email(value)[1] if value else value


Timezone = Annotated[str, Field(max_length=64), AfterValidator(_check_timezone)]
SlotInterval = Annotated[
    int, Field(ge=5, le=1440, description="Minutes between one slot's start and the next")
]

Currency = Annotated[
    str,
    StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z]{3}$"),
    Field(description="Three-letter code, such as INR"),
]
CompanyName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100, pattern=r"^[^\r\n]+$"),
]
Headline = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Intro = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
ContactPhone = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=30), AfterValidator(_check_phone)
]
ContactEmail = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=254), AfterValidator(_check_email)
]
ChangeNotice = Annotated[
    int,
    Field(
        ge=0,
        le=43_200,
        description="How many minutes before the start customers can still move or cancel",
    ),
]
CountryCode = Annotated[
    str,
    StringConstraints(strip_whitespace=True, pattern=r"^\+[1-9][0-9]{0,3}$"),
    Field(description="In front of every mobile number, such as +91"),
]
MobileDigits = Annotated[
    int, Field(ge=4, le=12, description="Digits of a mobile number after the country code")
]
DaysAhead = Annotated[
    int,
    Field(ge=1, le=730, description="The last day that can be booked, counted in days from today"),
]


class BusinessSettingsUpdate(PartialUpdate):
    model_config = ConfigDict(json_schema_extra={"example": {"slot_interval_minutes": 30}})

    company_name: CompanyName | None = None
    timezone: Timezone | None = None
    currency: Currency | None = None
    slot_interval_minutes: SlotInterval | None = None
    customer_change_notice_minutes: ChangeNotice | None = None
    booking_days_ahead: DaysAhead | None = None
    country_code: CountryCode | None = None
    mobile_digits: MobileDigits | None = None
    booking_headline: Headline | None = None
    booking_intro: Intro | None = None
    contact_phone: ContactPhone | None = None
    contact_email: ContactEmail | None = None


class BusinessPublic(BaseModel):
    """What the booking page needs to know about the company."""

    model_config = ConfigDict(from_attributes=True)

    company_name: str
    timezone: str
    currency: str
    customer_change_notice_minutes: int
    booking_days_ahead: int
    country_code: str
    mobile_digits: int
    booking_headline: str
    booking_intro: str
    contact_phone: str
    contact_email: str


class BusinessSettingsAdmin(BusinessPublic):
    slot_interval_minutes: int
    updated_at: datetime
