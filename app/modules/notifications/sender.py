"""Delivering one email, either for real (SMTP) or to the local test inbox."""

import logging
import smtplib
import ssl
from collections.abc import Callable
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid

from app.core.config import Settings

logger = logging.getLogger("uvicorn.error")

TIMEOUT_SECONDS = 10


@dataclass(frozen=True, slots=True)
class OutgoingEmail:
    sender_name: str
    recipient: str
    subject: str
    body: str


# Anything that takes an email and raises an exception when it cannot be delivered.
Sender = Callable[[OutgoingEmail], None]


def get_sender(settings: Settings) -> Sender:
    if settings.email_delivery == "smtp":
        return SmtpSender(settings)
    return send_to_local_inbox


def send_to_local_inbox(email: OutgoingEmail) -> None:
    """Nothing leaves this computer: the email stays readable in the database."""
    logger.info(
        'Local inbox: "%s" for %s. Read it at GET /api/v1/admin/emails',
        email.subject,
        email.recipient,
    )


class SmtpSender:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def __call__(self, email: OutgoingEmail) -> None:
        settings = self._settings
        message = EmailMessage()
        message["From"] = formataddr((email.sender_name, settings.email_from))
        message["To"] = email.recipient
        message["Subject"] = email.subject
        message["Date"] = formatdate()
        message["Message-ID"] = make_msgid(domain=settings.email_from.rpartition("@")[2])
        message.set_content(email.body)

        with self._connect() as server:
            if settings.smtp_username:
                server.login(settings.smtp_username, settings.smtp_password.get_secret_value())
            server.send_message(message)

    def _connect(self) -> smtplib.SMTP:
        host, port = self._settings.smtp_host, self._settings.smtp_port
        if self._settings.smtp_security == "tls":
            return smtplib.SMTP_SSL(
                host, port, timeout=TIMEOUT_SECONDS, context=ssl.create_default_context()
            )
        server = smtplib.SMTP(host, port, timeout=TIMEOUT_SECONDS)
        if self._settings.smtp_security == "starttls":
            try:
                server.starttls(context=ssl.create_default_context())
            except Exception:
                server.close()
                raise
        return server
