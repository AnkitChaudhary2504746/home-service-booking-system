"""Shape and validation of the data the self-service API receives and returns."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.core.schemas import EmailAddress
from app.modules.availability.schemas import Moment

AccessCode = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9]{6}$")]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, max_length=400)]


class AccessCodeRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid", json_schema_extra={"example": {"email": "customer@example.com"}}
    )

    email: EmailAddress


class AccessCodeResponse(BaseModel):
    detail: str


class AccessTokenRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"example": {"email": "customer@example.com", "code": "123456"}},
    )

    email: EmailAddress
    code: AccessCode


class AccessToken(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime


class CustomerReschedule(BaseModel):
    model_config = ConfigDict(
        extra="forbid", json_schema_extra={"example": {"starts_at": "2027-01-05T10:00:00"}}
    )

    starts_at: Moment


class CustomerCancel(BaseModel):
    model_config = ConfigDict(
        extra="forbid", json_schema_extra={"example": {"reason": "The tap is fixed."}}
    )

    reason: Reason = ""
