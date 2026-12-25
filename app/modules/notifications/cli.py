"""Switch on real emails. Sends a test email first, and saves only if that works:

python -m app.modules.notifications.cli
"""

import smtplib
from getpass import getpass
from pathlib import Path

from dotenv import set_key
from pydantic import SecretStr, TypeAdapter, ValidationError

from app.core.config import Settings, get_settings
from app.core.schemas import EmailAddress
from app.modules.notifications.sender import OutgoingEmail, SmtpSender

ENV_FILE = Path(".env")


def _ask_address() -> str:
    while True:
        try:
            return TypeAdapter(EmailAddress).validate_python(input("Your email address: "))
        except ValidationError as exc:
            print(f"  Not valid: {exc.errors()[0]['msg']}")


def _ask_password() -> str:
    # Google shows app passwords in groups of four; the spaces are not part of them.
    while not (password := "".join(getpass("App password (not shown): ").split())):
        print("  Please paste the app password.")
    return password


def _save(address: str, password: str) -> None:
    set_key(ENV_FILE, "EMAIL_FROM", address)
    set_key(ENV_FILE, "SMTP_USERNAME", address)
    set_key(ENV_FILE, "SMTP_PASSWORD", password)
    ENV_FILE.chmod(0o600)
    # Last, so that a half-written file never switches real emails on.
    set_key(ENV_FILE, "EMAIL_DELIVERY", "smtp")


def switch_on(settings: Settings, address: str, password: str) -> bool:
    """Send a test email from `address` to itself, then save the login in .env."""
    login = settings.model_copy(
        update={
            "email_from": address,
            "smtp_username": address,
            "smtp_password": SecretStr(password),
        }
    )
    test = OutgoingEmail(
        settings.app_name, address, "Your emails work", "Customers get real emails from now on."
    )
    try:
        SmtpSender(login)(test)
    except smtplib.SMTPAuthenticationError:
        print("The mail server refused this address or app password. Nothing changed.")
        return False
    except (OSError, smtplib.SMTPException) as exc:
        print(f"Could not send the test email ({type(exc).__name__}). Nothing changed.")
        return False
    _save(address, password)
    print(f"Test email sent to {address}, and the login is saved in .env.")
    print("Restart the server now: from then on, customers get real emails.")
    return True


def main() -> None:
    settings = get_settings()
    if not settings.smtp_host:
        print("Set SMTP_HOST in .env first, for example smtp.gmail.com.")
        return
    print(f"Mail server: {settings.smtp_host}. A test email goes to your own address.")
    switch_on(settings, _ask_address(), _ask_password())


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nStopped. Nothing changed.")
