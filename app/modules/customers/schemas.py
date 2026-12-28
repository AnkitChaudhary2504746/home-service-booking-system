"""Shape and validation of the data the customers API receives and returns."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.core.schemas import EmailAddress, MobileNumber, PartialUpdate, PersonName

Address = Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]


class CustomerCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "name": "Sample Customer",
                "email": "customer@example.com",
                "mobile_number": "+91 98765 00001",
                "address": "12 Example Street, Ahmedabad",
            }
        },
    )

    name: PersonName
    email: EmailAddress
    mobile_number: MobileNumber
    address: Address


class CustomerUpdate(PartialUpdate):
    """The email is missing on purpose, for every role. It is the customer's login: whoever could
    change it to their own address could log in as this customer."""

    model_config = ConfigDict(
        json_schema_extra={"example": {"address": "34 Example Road, Ahmedabad"}}
    )

    name: PersonName | None = None
    mobile_number: MobileNumber | None = None
    address: Address | None = None


class CustomerAdmin(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    mobile_number: str
    address: str
    created_at: datetime
    updated_at: datetime
