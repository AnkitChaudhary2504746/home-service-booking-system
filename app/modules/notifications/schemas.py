"""Shape and validation of the data the notifications API receives and returns."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.core.schemas import PartialUpdate
from app.modules.notifications.models import EmailKind, EmailStatus

Subject = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200, pattern=r"^[^\r\n]+$"),
]
Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


class EmailTemplateUpdate(PartialUpdate):
    model_config = ConfigDict(
        json_schema_extra={"example": {"subject": "Booking {booking_id} is confirmed"}}
    )

    subject: Subject | None = None
    body: Body | None = None
    is_active: bool | None = None


class EmailTemplateAdmin(BaseModel):
    kind: EmailKind
    subject: str
    body: str
    is_active: bool
    placeholders: list[str]


class EmailDelivery(BaseModel):
    """With "local", nothing leaves the server, even when an email is marked as sent."""

    mode: Literal["local", "smtp"]


class EmailAdmin(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: EmailKind
    booking_reference: str
    recipient: str
    subject: str
    body: str
    status: EmailStatus
    attempts: int
    next_attempt_at: datetime
    last_error: str
    created_at: datetime
    sent_at: datetime | None
