"""API schemas shared by every module."""

import re
from datetime import datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import Depends, Path, Query, status
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
)

# Matches PostgreSQL's INTEGER range, so oversized ids get a 422 instead of a database error.
MAX_ID = 2_147_483_647
PathId = Annotated[int, Path(ge=1, le=MAX_ID)]
QueryId = Annotated[int, Query(ge=1, le=MAX_ID)]
BodyId = Annotated[int, Field(ge=1, le=MAX_ID)]


def _normalize_mobile_number(value: str) -> str:
    """Accept "+91 98765-43210" and keep "+919876543210"."""
    number = re.sub(r"[\s().-]", "", value)
    if not re.fullmatch(r"\+?[0-9]{7,15}", number):
        raise ValueError("must contain 7 to 15 digits, optionally starting with +")
    return number


PersonName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
# Saved in lower case, because people type the same address in different ways.
EmailAddress = Annotated[EmailStr, Field(max_length=254), AfterValidator(str.lower)]
MobileNumber = Annotated[str, Field(max_length=30), AfterValidator(_normalize_mobile_number)]


class PartialUpdate(BaseModel):
    """Base for PATCH requests: only the fields that are sent will change."""

    model_config = ConfigDict(extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def reject_null(cls, value: object) -> object:
        # Runs only for fields that were sent. Leaving a field out is fine; null is not.
        if value is None:
            raise ValueError("must not be null; leave the field out to keep its current value")
        return value


def in_timezone[ModelT: BaseModel](model: ModelT, timezone: ZoneInfo) -> ModelT:
    """Return a copy with every date and time shown in the given time zone."""

    def convert(value: object) -> object:
        if isinstance(value, datetime):
            return value.astimezone(timezone)
        if isinstance(value, BaseModel):
            return in_timezone(value, timezone)
        if isinstance(value, list):
            return [convert(item) for item in value]
        return value

    fields = type(model).model_fields
    return model.model_copy(update={name: convert(getattr(model, name)) for name in fields})


class ErrorResponse(BaseModel):
    detail: str


# Shown in the API docs, so readers know which errors an endpoint can return.
NOT_FOUND = {status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}}
CONFLICT = {status.HTTP_409_CONFLICT: {"model": ErrorResponse}}


class Page[ItemT](BaseModel):
    items: list[ItemT]
    total: int
    limit: int
    offset: int


class PaginationParams(BaseModel):
    limit: int
    offset: int


def get_pagination(
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> PaginationParams:
    return PaginationParams(limit=limit, offset=offset)


Pagination = Annotated[PaginationParams, Depends(get_pagination)]
