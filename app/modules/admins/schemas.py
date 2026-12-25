"""Shape and validation of the data the admin accounts API receives and returns."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from app.core.schemas import BodyId, EmailAddress, PartialUpdate, PersonName
from app.modules.roles.schemas import RoleSummary

MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 128

# SecretStr keeps passwords out of logs and error messages.
NewPassword = Annotated[
    SecretStr, Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH)
]


class AdminCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: PersonName
    email: EmailAddress
    role_id: BodyId
    password: NewPassword


class AdminUpdate(PartialUpdate):
    model_config = ConfigDict(json_schema_extra={"example": {"is_active": False}})

    name: PersonName | None = None
    role_id: BodyId | None = None
    password: NewPassword | None = None
    is_active: bool | None = None


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: Annotated[SecretStr, Field(max_length=MAX_PASSWORD_LENGTH)]
    new_password: NewPassword


class AdminAccount(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    role: RoleSummary
    is_active: bool
    created_at: datetime
    updated_at: datetime


class AdminToken(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime
