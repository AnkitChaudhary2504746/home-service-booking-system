"""Shape and validation of the data the providers API receives and returns."""

from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.core.schemas import BodyId, EmailAddress, MobileNumber, PartialUpdate, PersonName
from app.modules.catalog.schemas import CategoryPublic


def _remove_repeated_skills(skills: list[str]) -> list[str]:
    """Keep the first spelling of each skill: ["Wiring", "wiring"] becomes ["Wiring"]."""
    unique: dict[str, str] = {}
    for skill in skills:
        unique.setdefault(skill.lower(), skill)
    return list(unique.values())


SkillName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
Skills = Annotated[list[SkillName], Field(max_length=50), AfterValidator(_remove_repeated_skills)]
ServiceIds = Annotated[set[BodyId], Field(max_length=500)]


class ProviderCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "name": "Sample Provider",
                "email": "provider@example.com",
                "mobile_number": "+91 98765 43210",
                "skills": ["Pipe fitting", "Leak detection"],
                "service_ids": [1],
            }
        },
    )

    name: PersonName
    email: EmailAddress
    mobile_number: MobileNumber
    skills: Skills = []
    service_ids: ServiceIds = set()
    is_active: bool = True


class ProviderUpdate(PartialUpdate):
    model_config = ConfigDict(json_schema_extra={"example": {"service_ids": [1, 2]}})

    name: PersonName | None = None
    email: EmailAddress | None = None
    mobile_number: MobileNumber | None = None
    skills: Skills | None = None
    service_ids: ServiceIds | None = None
    is_active: bool | None = None


class OfferedService(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    is_active: bool


class ProviderAdmin(BaseModel):
    """What admins see. Contact details must never be added to a customer endpoint."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    mobile_number: str
    skills: list[str]
    services: list[OfferedService]
    categories: list[CategoryPublic]
    is_active: bool
    created_at: datetime
    updated_at: datetime
