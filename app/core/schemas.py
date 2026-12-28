"""API schemas shared by every module."""

import re
import unicodedata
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


def normalize_phone_number(value: str) -> str:
    """Accept "+91 98765-43210" and keep "+919876543210"."""
    number = re.sub(r"[\s().-]", "", value)
    if not re.fullmatch(r"\+?[0-9]{1,15}", number):
        raise ValueError("must contain only digits, optionally starting with +")
    return number


def _check_person_name(value: str) -> str:
    """Letters of every language. Many of them, as in Hindi, are written with extra marks."""
    if not all(unicodedata.category(c)[0] in "LM" or c in " .'’-" for c in value):
        raise ValueError("must contain only letters, spaces, dots, hyphens and apostrophes")
    if sum(unicodedata.category(c)[0] == "L" for c in value) < 2:
        raise ValueError("must contain at least 2 letters")
    return value


PersonName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=2, max_length=100),
    AfterValidator(_check_person_name),
]
# Saved in lower case, because people type the same address in different ways.
EmailAddress = Annotated[EmailStr, Field(max_length=254), AfterValidator(str.lower)]
# How long it has to be is a business setting: see BusinessSettingsService.read_mobile_number.
MobileNumber = Annotated[str, Field(max_length=30), AfterValidator(normalize_phone_number)]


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
