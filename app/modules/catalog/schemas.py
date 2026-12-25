"""Shape and validation of the data the catalog API receives and returns."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.core.schemas import BodyId, PartialUpdate

CategoryName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=50)]
ServiceName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
ServiceDescription = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
]
ServicePrice = Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)]
# The admin chooses the length of each service; the limit of one day only catches typing mistakes.
ServiceDuration = Annotated[int, Field(ge=1, le=1440, description="Length of one visit in minutes")]


class CategoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"example": {"name": "Plumbing"}})

    name: CategoryName
    is_active: bool = True


class CategoryUpdate(PartialUpdate):
    model_config = ConfigDict(json_schema_extra={"example": {"is_active": False}})

    name: CategoryName | None = None
    is_active: bool | None = None


class CategoryPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class CategoryAdmin(CategoryPublic):
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ServiceCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "name": "Tap repair",
                "description": "Fix a leaking or broken tap.",
                "category_id": 1,
                "price": "499.00",
                "duration_minutes": 60,
            }
        },
    )

    name: ServiceName
    description: ServiceDescription
    category_id: BodyId
    price: ServicePrice
    duration_minutes: ServiceDuration
    is_active: bool = True


class ServiceUpdate(PartialUpdate):
    model_config = ConfigDict(
        json_schema_extra={"example": {"price": "549.00", "is_active": False}}
    )

    name: ServiceName | None = None
    description: ServiceDescription | None = None
    category_id: BodyId | None = None
    price: ServicePrice | None = None
    duration_minutes: ServiceDuration | None = None
    is_active: bool | None = None


class ServicePublic(BaseModel):
    """What customers see."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    category: CategoryPublic
    price: Decimal
    duration_minutes: int


class ServiceAdmin(ServicePublic):
    """What admins see."""

    is_active: bool
    created_at: datetime
    updated_at: datetime
