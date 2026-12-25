"""Shape and validation of the business settings."""

from datetime import datetime
from typing import Annotated
from zoneinfo import available_timezones

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.core.schemas import PartialUpdate


def _check_timezone(value: str) -> str:
    if value not in available_timezones():
        raise ValueError("must be a time zone name such as Asia/Kolkata")
    return value


Timezone = Annotated[str, Field(max_length=64), AfterValidator(_check_timezone)]
SlotInterval = Annotated[
    int, Field(ge=5, le=1440, description="Minutes between one slot's start and the next")
]

Currency = Annotated[
    str,
    StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z]{3}$"),
    Field(description="Three-letter code, such as INR"),
]
CompanyName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100, pattern=r"^[^\r\n]+$"),
]
ChangeNotice = Annotated[
    int,
    Field(
        ge=0,
        le=43_200,
        description="How many minutes before the start customers can still move or cancel",
    ),
]


class BusinessSettingsUpdate(PartialUpdate):
    model_config = ConfigDict(json_schema_extra={"example": {"slot_interval_minutes": 30}})

    company_name: CompanyName | None = None
    timezone: Timezone | None = None
    currency: Currency | None = None
    slot_interval_minutes: SlotInterval | None = None
    customer_change_notice_minutes: ChangeNotice | None = None


class BusinessSettingsAdmin(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    company_name: str
    timezone: str
    currency: str
    slot_interval_minutes: int
    customer_change_notice_minutes: int
    updated_at: datetime
