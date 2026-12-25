"""Database tables for email templates and the outbox."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, Index, String, Text, func, text, true
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, text_enum


class EmailKind(StrEnum):
    BOOKING_CREATED = "booking_created"
    BOOKING_RESCHEDULED = "booking_rescheduled"
    BOOKING_CANCELLED = "booking_cancelled"
    BOOKING_STATUS_CHANGED = "booking_status_changed"
    BOOKING_NEW_TIME_NEEDED = "booking_new_time_needed"
    BOOKING_TIME_STAYS = "booking_time_stays"
    BOOKING_PROVIDER_CHANGED = "booking_provider_changed"
    ACCESS_CODE = "access_code"
    LOGIN_CODE = "login_code"


# These contain a secret code, and customers cannot do without them.
CODE_KINDS = {EmailKind.ACCESS_CODE, EmailKind.LOGIN_CODE}


class EmailStatus(StrEnum):
    QUEUED = "queued"
    SENT = "sent"
    FAILED = "failed"


class EmailTemplate(TimestampMixin, Base):
    """The wording of one kind of email. Admins can change it."""

    __tablename__ = "email_templates"

    kind: Mapped[EmailKind] = mapped_column(text_enum(EmailKind, length=50), primary_key=True)
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(server_default=true())


class Email(Base):
    """One email in the outbox: waiting, sent or failed."""

    __tablename__ = "emails"
    __table_args__ = (
        # Keeps "what should be sent next?" fast, however many old emails there are.
        Index("ix_emails_queued", "next_attempt_at", postgresql_where=text("status = 'queued'")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[EmailKind] = mapped_column(text_enum(EmailKind, length=50))
    # Empty when the email is not about one booking.
    booking_reference: Mapped[str] = mapped_column(String(20), index=True)
    recipient: Mapped[str] = mapped_column(String(254))
    subject: Mapped[str] = mapped_column(String(500))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[EmailStatus] = mapped_column(
        text_enum(EmailStatus, length=20), server_default=EmailStatus.QUEUED.value
    )
    attempts: Mapped[int] = mapped_column(server_default="0")
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_error: Mapped[str] = mapped_column(String(500), server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
