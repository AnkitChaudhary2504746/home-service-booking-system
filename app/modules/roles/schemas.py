"""Shape and validation of the data the roles API receives and returns."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.core.schemas import PartialUpdate
from app.modules.roles.models import Access

RoleName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=50)]


class Permissions(BaseModel):
    """One field for each `Area`. An area that is left out is closed."""

    model_config = ConfigDict(extra="forbid")

    bookings: Access = Access.NONE
    customers: Access = Access.NONE
    providers: Access = Access.NONE
    services: Access = Access.NONE
    emails: Access = Access.NONE
    settings: Access = Access.NONE


class RoleCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "name": "Reception",
                "permissions": {"bookings": "manage", "customers": "manage", "services": "view"},
            }
        },
    )

    name: RoleName
    permissions: Permissions


class RoleUpdate(PartialUpdate):
    model_config = ConfigDict(json_schema_extra={"example": {"name": "Front desk"}})

    name: RoleName | None = None
    permissions: Permissions | None = None


class RoleSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    full_access: bool
    permissions: Permissions


class RoleAdmin(RoleSummary):
    created_at: datetime
    updated_at: datetime
