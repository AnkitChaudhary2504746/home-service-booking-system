"""Business rules for emails. Knows nothing about HTTP."""

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError, ForbiddenError, InvalidInputError, NotFoundError
from app.core.schemas import in_timezone
from app.modules.business.service import BusinessSettingsService
from app.modules.notifications.models import (
    CODE_KINDS,
    Email,
    EmailKind,
    EmailStatus,
    EmailTemplate,
)
from app.modules.notifications.repository import NotificationRepository
from app.modules.notifications.schemas import (
    EmailAdmin,
    EmailTemplateAdmin,
    EmailTemplateUpdate,
)
from app.modules.notifications.sender import OutgoingEmail, Sender
from app.modules.notifications.templates import PLACEHOLDERS, fill_in, find_unknown_placeholders

# How long to wait after each failed attempt. After the last one the email is marked as failed.
RETRY_DELAYS = [timedelta(minutes=minutes) for minutes in (1, 5, 30, 120)]


class NotificationService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._notifications = NotificationRepository(db)
        self._business = BusinessSettingsService(db)

    # Outbox

    def queue(
        self,
        kind: EmailKind,
        *,
        recipient: str,
        values: Mapping[str, str],
        booking_reference: str = "",
    ) -> bool:
        """Add an email to the outbox, as part of the caller's transaction.

        This does not commit: the email is saved together with the change it is about.
        Returns False if an admin has switched this kind of email off.
        """
        template = self._notifications.get_template(kind)
        if not template.is_active:
            return False
        values = {**values, "company": self._business.get_settings().company_name}
        self._notifications.add_email(
            Email(
                kind=kind,
                booking_reference=booking_reference,
                recipient=recipient,
                # A subject must be a single line, whatever a customer typed as their name.
                subject=" ".join(fill_in(template.subject, values).split())[:500],
                body=fill_in(template.body, values),
            )
        )
        return True

    def is_switched_on(self, kind: EmailKind) -> bool:
        return self._notifications.get_template(kind).is_active

    def deliver_next(self, send: Sender) -> bool:
        """Send one waiting email. Returns False when there is nothing to send."""
        now = datetime.now(UTC)
        email = self._notifications.take_next_due(now)
        if email is None:
            return False

        email.attempts += 1
        try:
            send(
                OutgoingEmail(
                    sender_name=self._business.get_settings().company_name,
                    recipient=email.recipient,
                    subject=email.subject,
                    body=email.body,
                )
            )
        except Exception as exc:  # Whatever went wrong, one bad email must not stop the others.
            email.last_error = f"{type(exc).__name__}: {exc}"[:500]
            if email.attempts > len(RETRY_DELAYS):
                email.status = EmailStatus.FAILED
            else:
                email.next_attempt_at = now + RETRY_DELAYS[email.attempts - 1]
        else:
            email.status = EmailStatus.SENT
            email.sent_at = now
            email.last_error = ""
            if email.kind in CODE_KINDS and get_settings().email_delivery == "smtp":
                email.body = "(erased after sending, because it contained a secret code)"
        self._db.commit()
        return True

    def list_emails(
        self,
        *,
        status: EmailStatus | None = None,
        booking_reference: str | None = None,
        recipient: str | None = None,
        show_codes: bool,
        limit: int,
        offset: int,
    ) -> tuple[list[EmailAdmin], int]:
        """With a login code, anyone could log in as that customer: only full access shows it."""
        items, total = self._notifications.list_emails(
            status=status,
            booking_reference=booking_reference,
            recipient=recipient,
            limit=limit,
            offset=offset,
        )
        return [self._describe(email, show_codes) for email in items], total

    def retry_email(self, email_id: int, *, show_codes: bool) -> EmailAdmin:
        """Put a failed email back in the queue."""
        email = self._notifications.get_email_for_update(email_id)
        if email is None:
            raise NotFoundError("Email not found")
        if email.status != EmailStatus.FAILED:
            raise ConflictError(f"Only failed emails can be retried; this one is {email.status}")
        email.status = EmailStatus.QUEUED
        email.attempts = 0
        email.next_attempt_at = datetime.now(UTC)
        self._db.commit()
        return self._describe(email, show_codes)

    # Templates

    def list_templates(self) -> list[EmailTemplateAdmin]:
        return [self._describe_template(t) for t in self._notifications.list_templates()]

    def update_template(
        self, kind: EmailKind, data: EmailTemplateUpdate, *, may_change_codes: bool
    ) -> EmailTemplateAdmin:
        """Who writes the email with the code can also put the code into a link to their own
        website. So this needs the same access as seeing the codes."""
        if kind in CODE_KINDS and not may_change_codes:
            raise ForbiddenError("Only full access can change an email that contains a code")
        for text in (data.subject, data.body):
            unknown = find_unknown_placeholders(kind, text or "")
            if unknown:
                raise InvalidInputError(
                    f"Unknown placeholder: {', '.join(unknown)}. "
                    f"Available: {', '.join(PLACEHOLDERS[kind])}"
                )
        if kind in CODE_KINDS:
            if data.is_active is False:
                raise InvalidInputError("Customers need this email to log in or open a booking")
            if data.body is not None and "{code}" not in data.body:
                raise InvalidInputError("The body must contain {code}")
            if data.subject is not None and "{code}" in data.subject:
                raise InvalidInputError("The subject must not contain {code}: subjects are logged")

        template = self._notifications.get_template(kind)
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(template, field, value)
        self._db.commit()
        return self._describe_template(template)

    # Helpers

    def _describe(self, email: Email, show_codes: bool) -> EmailAdmin:
        described = EmailAdmin.model_validate(email)
        if email.kind in CODE_KINDS and not show_codes:
            described.body = "(hidden, because it contains a secret code)"
        return in_timezone(described, self._business.get_timezone())

    @staticmethod
    def _describe_template(template: EmailTemplate) -> EmailTemplateAdmin:
        return EmailTemplateAdmin(
            kind=template.kind,
            subject=template.subject,
            body=template.body,
            is_active=template.is_active,
            placeholders=list(PLACEHOLDERS[template.kind]),
        )
