"""Database queries for email templates and the outbox. No business rules here."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.notifications.models import Email, EmailKind, EmailStatus, EmailTemplate


class NotificationRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def get_template(self, kind: EmailKind) -> EmailTemplate:
        # The migration creates one row per kind, so a missing one is a broken database.
        return self._db.get_one(EmailTemplate, kind)

    def list_templates(self) -> Sequence[EmailTemplate]:
        return self._db.scalars(select(EmailTemplate).order_by(EmailTemplate.kind)).all()

    def add_email(self, email: Email) -> None:
        self._db.add(email)

    def get_email_for_update(self, email_id: int) -> Email | None:
        return self._db.get(Email, email_id, with_for_update=True)

    def take_next_due(self, now: datetime) -> Email | None:
        """Lock the next email to send. Emails locked by another worker are skipped."""
        return self._db.scalar(
            select(Email)
            .where(Email.status == EmailStatus.QUEUED, Email.next_attempt_at <= now)
            .order_by(Email.next_attempt_at, Email.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )

    def list_emails(
        self,
        *,
        status: EmailStatus | None,
        booking_reference: str | None,
        recipient: str | None,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[Email], int]:
        """Return one page of matching emails, newest first, and the total number of matches."""
        filters = []
        if status is not None:
            filters.append(Email.status == status)
        if booking_reference:
            filters.append(Email.booking_reference == booking_reference)
        if recipient:
            filters.append(Email.recipient.icontains(recipient, autoescape=True))

        total = self._db.scalar(select(func.count()).select_from(Email).where(*filters)) or 0
        emails = self._db.scalars(
            select(Email).where(*filters).order_by(Email.id.desc()).limit(limit).offset(offset)
        ).all()
        return emails, total
