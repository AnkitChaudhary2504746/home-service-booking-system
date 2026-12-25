"""The command that switches on real emails."""

import socket

import pytest
from aiosmtpd.controller import Controller
from aiosmtpd.smtp import AuthResult

from app.core.config import Settings
from app.modules.notifications import cli

ADDRESS = "owner@example.com"
PASSWORD = "it's#a\\test"  # characters that are easy to break in a .env file
BEFORE = "# a comment\nEMAIL_DELIVERY=local\nEMAIL_FROM=\nSMTP_PASSWORD=\nSECRET_KEY=keep-me\n"


@pytest.fixture
def env_file(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    path.write_text(BEFORE)
    monkeypatch.setattr(cli, "ENV_FILE", path)
    return path


@pytest.fixture
def mail_server():
    """Accepts one password and remembers who got an email."""
    received = []

    class Inbox:
        async def handle_DATA(self, server, session, envelope):
            received.extend(envelope.rcpt_tos)
            return "250 OK"

    def check(server, session, envelope, mechanism, auth):
        return AuthResult(success=auth.password == PASSWORD.encode())

    with socket.create_server(("127.0.0.1", 0)) as probe:
        port = probe.getsockname()[1]
    controller = Controller(
        Inbox(), hostname="127.0.0.1", port=port, authenticator=check, auth_require_tls=False
    )
    controller.start()
    settings = Settings(
        _env_file=None,
        database_url="unused",
        secret_key="x" * 32,
        smtp_host="127.0.0.1",
        smtp_port=port,
        smtp_security="none",
    )
    yield settings, received
    controller.stop()


def test_saves_the_login_after_a_test_email(env_file, mail_server, monkeypatch):
    settings, received = mail_server
    # Real environment variables win over the file, and the tests set this one.
    monkeypatch.delenv("EMAIL_DELIVERY")

    assert cli.switch_on(settings, ADDRESS, PASSWORD) is True

    assert received == [ADDRESS]
    saved = Settings(
        _env_file=env_file, database_url="unused", secret_key="x" * 32, smtp_host="mail"
    )
    assert (saved.email_delivery, saved.email_from, saved.smtp_username) == (
        "smtp",
        ADDRESS,
        ADDRESS,
    )
    assert saved.smtp_password.get_secret_value() == PASSWORD
    assert "SECRET_KEY=keep-me" in env_file.read_text()
    assert env_file.stat().st_mode & 0o777 == 0o600


def test_a_wrong_password_changes_nothing(env_file, mail_server, capsys):
    settings, received = mail_server

    assert cli.switch_on(settings, ADDRESS, "wrong-one") is False

    assert received == []
    assert env_file.read_text() == BEFORE
    output = capsys.readouterr().out
    assert "Nothing changed" in output
    assert "wrong-one" not in output


def test_an_unreachable_server_changes_nothing(env_file, mail_server):
    settings, _ = mail_server
    offline = settings.model_copy(update={"smtp_port": 1})

    assert cli.switch_on(offline, ADDRESS, PASSWORD) is False
    assert env_file.read_text() == BEFORE


def test_spaces_in_a_google_app_password_are_removed(monkeypatch):
    monkeypatch.setattr(cli, "getpass", lambda _: "abcd efgh ijkl mnop")
    assert cli._ask_password() == "abcdefghijklmnop"
