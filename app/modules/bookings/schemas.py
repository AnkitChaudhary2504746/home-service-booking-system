"""Shape and validation of the data the bookings API receives and returns."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated

from fastapi import Path
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.core.schemas import BodyId, EmailAddress, ErrorResponse, MobileNumber, PersonName
from app.modules.availability.schemas import Moment
from app.modules.bookings.models import BookingAction, BookingStatus
from app.modules.customers.schemas import Address

BookingReference = Annotated[
    str, Path(pattern=r"^BK-\d{4}-\d{5,10}$", examples=["BK-2026-00125"], description="Booking ID")
]
IssueDescription = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class BookingCreate(BaseModel):
    """Everything a booking needs. For customers who book themselves, the email is their login."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "name": "Sample Customer",
                "email": "customer@example.com",
                "mobile_number": "+91 98765 00001",
                "service_id": 7,
                "issue_description": "The kitchen tap is leaking.",
                "address": "12 Example Street, Ahmedabad",
                "starts_at": "2027-01-04T10:00:00",
            }
        },
    )

    name: PersonName
    email: EmailAddress
    mobile_number: MobileNumber
    service_id: BodyId
    issue_description: IssueDescription
    address: Address
    starts_at: Moment


class BookingStatusChange(BaseModel):
    model_config = ConfigDict(
        extra="forbid", json_schema_extra={"example": {"status": "in_progress", "note": ""}}
    )

    status: BookingStatus
    note: Note = ""


class BookingReschedule(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {"starts_at": "2027-01-05T10:00:00", "note": "Customer asked by phone"}
        },
    )

    starts_at: Moment
    note: Note = ""


class BookingAssign(BaseModel):
    model_config = ConfigDict(
        extra="forbid", json_schema_extra={"example": {"provider_id": 1, "note": ""}}
    )

    provider_id: BodyId
    note: Note = ""


class NamedItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class BookingCustomer(NamedItem):
    email: str


class BookingFacts(BaseModel):
    """What both customers and admins see of a booking."""

    model_config = ConfigDict(from_attributes=True)

    reference: str
    status: BookingStatus
    service: NamedItem
    starts_at: datetime
    ends_at: datetime
    contact_name: str
    contact_mobile_number: str
    address: str
    issue_description: str
    price: Decimal
    needs_new_time: bool = Field(
        description="The provider cannot come. Move the booking or change its provider."
    )


class BookingConfirmation(BookingFacts):
    """What customers see.

    Of the provider only the name, never the contact details. The history stays out, because it
    contains internal notes.
    """

    provider_name: str | None = Field(description="Who comes. Null while nobody can.")
    can_change: bool = Field(description="May the customer still move or cancel it?")
    can_move: bool = Field(description="False if nobody does this service any more")


class BookingAdmin(BookingFacts):
    customer: BookingCustomer
    provider: NamedItem
    is_late: bool = Field(description="It should have started already, but nobody started it")
    created_at: datetime
    updated_at: datetime


class BookingEventAdmin(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    action: BookingAction
    status: BookingStatus
    starts_at: datetime
    provider: NamedItem
    note: str
    created_at: datetime


class BookingDetail(BookingAdmin):
    history: list[BookingEventAdmin]
    customer_asked: bool = Field(description="Waiting for the customer to choose a new time")


class TimeUnavailableResponse(ErrorResponse):
    # Missing when the conflict has another cause, such as sending the same form twice.
    suggested_times: list[datetime] = []
