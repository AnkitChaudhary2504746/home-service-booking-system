import re
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import update

from app.modules.accounts.models import CustomerLogin
from assistant.agent import Agent
from assistant.backend import Backend
from assistant.conversation import Conversation
from assistant.logins import DatabaseLogins
from customer_site.formatting import short_day
from tests.assistant.fakes import Phone, ScriptedAi
from tests.helpers import MONDAY, period

EMAIL = "customer@example.com"
PROFILE = {
    "name": "Test Customer",
    "mobile_number": "+919876500001",
    "address": "12 Example Street, Ahmedabad",
}


@pytest.fixture
def ai():
    return ScriptedAi()


@pytest.fixture
def logins(db):
    return DatabaseLogins(lambda: db)


@pytest.fixture
def new_conversation(client, ai, logins):
    """Like after a restart: the logins are still there, but no chat."""
    return lambda: Conversation(Backend(client), Agent(ai), logins)


@pytest.fixture
def phone(new_conversation):
    return Phone(new_conversation())


@pytest.fixture
def working(provider, set_hours):
    """Somebody who repairs taps on Mondays and Tuesdays."""
    set_hours(provider, period("monday", "09:00", "12:00"), period("tuesday", "14:00", "16:00"))
    return provider


@pytest.fixture
def log_in(login_as, logins):
    """Log in without the emailed code."""

    def _log_in(customer="IN.1", email=EMAIL):
        token = login_as(email)["Authorization"].removeprefix("Bearer ")
        logins.save(customer, token, datetime.now(UTC) + timedelta(days=30))
        return {"Authorization": f"Bearer {token}"}

    return _log_in


@pytest.fixture
def minutes_later(db):
    """There is at most one new code a minute, so a second login has to wait."""

    def _minutes_later():
        db.execute(
            update(CustomerLogin).values(created_at=CustomerLogin.created_at - timedelta(minutes=2))
        )
        db.commit()

    return _minutes_later


@pytest.fixture
def known(client, log_in):
    """A customer who is logged in, and whose details we have."""
    headers = log_in()
    assert client.put("/api/v1/me/profile", json=PROFILE, headers=headers).status_code == 200
    return headers


@pytest.fixture
def newest_code(emails):
    def _newest_code():
        body = [email["body"] for email in emails() if email["kind"] == "login_code"][-1]
        return re.search(r"\b\d{6}\b", body).group()

    return _newest_code


@pytest.fixture
def at_summary(phone, working, known):
    """Everything is chosen. The customer only has to confirm."""
    phone.write("hi")
    phone.tap("Book a visit")
    phone.tap("Tap repair")
    phone.tap(short_day(MONDAY))
    phone.tap("10:00 AM")
    phone.write("The kitchen tap is leaking.")
    return phone
