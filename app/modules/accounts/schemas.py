"""Shape and validation of the data the accounts API receives and returns."""

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.core.access_codes import AccessCode
from app.core.schemas import BodyId, EmailAddress, MobileNumber, PersonName
from app.modules.availability.schemas import Moment
from app.modules.bookings.schemas import IssueDescription
from app.modules.customers.schemas import Address


class LoginCodeRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid", json_schema_extra={"example": {"email": "customer@example.com"}}
    )

    email: EmailAddress


class LoginCodeResponse(BaseModel):
    detail: str


class LoginRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"example": {"email": "customer@example.com", "code": "123456"}},
    )

    email: EmailAddress
    code: AccessCode


class LoginToken(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime


class ProfileUpdate(BaseModel):
    """The email is missing on purpose: it is the login, so only an admin can change it."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "name": "Sample Customer",
                "mobile_number": "+91 98765 00001",
                "address": "12 Example Street, Ahmedabad",
            }
        },
    )

    name: PersonName
    mobile_number: MobileNumber
    address: Address


class CustomerBooking(BaseModel):
    """The booking form. The email is missing on purpose: it always is the one of the login."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "name": "Sample Customer",
                "mobile_number": "+91 98765 00001",
                "address": "12 Example Street, Ahmedabad",
                "service_id": 7,
                "issue_description": "The kitchen tap is leaking.",
                "starts_at": "2027-01-04T10:00:00",
            }
        },
    )

    name: PersonName
    mobile_number: MobileNumber
    address: Address
    service_id: BodyId
    issue_description: IssueDescription
    starts_at: Moment


class Profile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    mobile_number: str
    address: str


class Account(BaseModel):
    email: str
    # Missing until somebody who is new here has filled in their details.
    profile: Profile | None


class BookingPeriod(StrEnum):
    UPCOMING = "upcoming"
    PAST = "past"
