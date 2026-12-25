import socket
from datetime import UTC, datetime, timedelta
from email import message_from_bytes, policy
from smtplib import SMTPNotSupportedError

import pytest
from aiosmtpd.controller import Controller
from pydantic import ValidationError
from sqlalchemy import select, update

from app.core.config import Settings
from app.modules.notifications.models import Email
from app.modules.notifications.sender import OutgoingEmail, SmtpSender
from app.modules.notifications.service import RETRY_DELAYS, NotificationService
from tests.helpers import ADMIN, period


@pytest.fixture
def booking(provider, set_hours, book):
    set_hours(provider, period("monday", "09:00", "13:00"))
    return book()


@pytest.fixture
def make_due(db):
    """Pretend that the waiting time before the next attempt has passed."""

    def _make_due():
        db.execute(update(Email).values(next_attempt_at=datetime.now(UTC) - timedelta(seconds=1)))
        db.commit()

    return _make_due


def broken_sender(_: OutgoingEmail) -> None:
    raise ConnectionRefusedError("mail server is down")


def test_waiting_email_is_sent_once(db, booking, emails):
    delivered = []
    service = NotificationService(db)

    assert service.deliver_next(delivered.append) is True
    assert service.deliver_next(delivered.append) is False

    [email] = emails(status="sent")
    assert email["sent_at"] is not None
    assert [e.recipient for e in delivered] == ["customer@example.com"]


def test_failed_email_is_tried_again_later_and_then_given_up(client, db, booking, emails, make_due):
    service = NotificationService(db)
    assert service.deliver_next(broken_sender) is True
    assert service.deliver_next(broken_sender) is False  # not due yet

    [email] = emails(status="queued")
    assert "mail server is down" in email["last_error"]

    for _ in RETRY_DELAYS:
        make_due()
        assert service.deliver_next(broken_sender) is True
    [email] = emails(status="failed")
    assert email["attempts"] == len(RETRY_DELAYS) + 1
    make_due()
    assert service.deliver_next(broken_sender) is False

    # An admin can send it again once the problem is solved.
    assert client.post(f"{ADMIN}/emails/{email['id']}/retry").json()["status"] == "queued"
    make_due()
    service.deliver_next(lambda _: None)
    assert emails()[0]["status"] == "sent"
    assert client.post(f"{ADMIN}/emails/{email['id']}/retry").status_code == 409
    assert client.post(f"{ADMIN}/emails/999999/retry").status_code == 404


def test_booking_survives_a_broken_mail_server(client, db, booking):
    NotificationService(db).deliver_next(broken_sender)

    detail = client.get(f"{ADMIN}/bookings/{booking['reference']}").json()
    assert detail["status"] == "confirmed"


def smtp_settings(**overrides) -> Settings:
    values = {
        "database_url": "unused",
        "secret_key": "x" * 32,
        "email_delivery": "smtp",
        "email_from": "bookings@example.com",
        "smtp_host": "127.0.0.1",
        "smtp_security": "none",
        **overrides,
    }
    return Settings(_env_file=None, **values)


@pytest.fixture
def mail_server():
    """A real mail server on this computer, without encryption, that remembers what it got."""

    class Inbox:
        def __init__(self):
            self.received = []

        async def handle_DATA(self, server, session, envelope):
            self.received.append(envelope)
            return "250 OK"

    with socket.create_server(("127.0.0.1", 0)) as probe:
        port = probe.getsockname()[1]
    inbox = Inbox()
    controller = Controller(inbox, hostname="127.0.0.1", port=port)
    controller.start()
    yield port, inbox.received
    controller.stop()


def test_smtp_sender_delivers_through_a_real_mail_server(mail_server):
    port, received = mail_server

    SmtpSender(smtp_settings(smtp_port=port))(
        OutgoingEmail("Acme, Repairs", "customer@example.com", "Preis ₹499", "Hello Zoë\n₹499")
    )

    [envelope] = received
    message = message_from_bytes(envelope.content, policy=policy.default)
    assert envelope.rcpt_tos == ["customer@example.com"]
    assert message["From"] == '"Acme, Repairs" <bookings@example.com>'
    assert message["Subject"] == "Preis ₹499"
    assert message.get_content().replace("\r\n", "\n").strip() == "Hello Zoë\n₹499"


def test_smtp_never_falls_back_to_an_unencrypted_connection(mail_server):
    port, received = mail_server

    with pytest.raises(SMTPNotSupportedError):
        SmtpSender(smtp_settings(smtp_port=port, smtp_security="starttls"))(
            OutgoingEmail("Acme", "customer@example.com", "Hi", "Hello")
        )

    assert received == []


@pytest.mark.parametrize("missing", ["smtp_host", "email_from"])
def test_incomplete_smtp_settings_stop_the_app_at_startup(missing):
    with pytest.raises(ValidationError, match="needs SMTP_HOST and EMAIL_FROM"):
        smtp_settings(**{missing: ""})


def test_outbox_can_be_filtered(client, booking, emails):
    assert len(emails(booking_reference=booking["reference"], recipient="CUSTOMER@")) == 1
    assert emails(booking_reference="BK-2000-00001") == []
    assert emails(status="failed") == []


def test_code_is_erased_after_real_delivery_only(client, db, booking, monkeypatch):
    from app.modules.notifications import service as module

    url = f"/api/v1/bookings/{booking['reference']}/access-code"
    client.post(url, json={"email": "customer@example.com"})
    monkeypatch.setattr(module, "get_settings", smtp_settings)
    service = NotificationService(db)
    while service.deliver_next(lambda _: None):
        pass

    created, code = db.scalars(select(Email).order_by(Email.id)).all()
    assert "Tap repair" in created.body
    assert code.body.startswith("(erased")


def test_admin_can_see_that_emails_are_not_really_sent(client):
    assert client.get(f"{ADMIN}/email-delivery").json() == {"mode": "local"}
