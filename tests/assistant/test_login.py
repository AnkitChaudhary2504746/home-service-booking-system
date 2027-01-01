"""Logging in inside the chat, with the real API and codes that were really sent."""

import re
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from assistant.backend import BackendUnavailable
from tests.assistant.conftest import EMAIL
from tests.assistant.fakes import Phone, calls, says

IN_30_DAYS = datetime.now(UTC) + timedelta(days=30)


@pytest.fixture
def asked(phone, client):
    """The customer has to send an email address."""
    phone.write("hi")
    phone.tap("My bookings")
    return phone


@pytest.fixture
def code_sent(asked):
    asked.write(EMAIL)
    return asked


@pytest.fixture
def codes(emails):
    """How many codes were sent, and to whom."""
    return lambda: [e["recipient"] for e in emails() if e["kind"] == "login_code"]


def test_the_address_gets_a_code(code_sent, codes):
    assert f"We sent a code with 6 digits to {EMAIL}" in code_sent.screen.text
    assert code_sent.titles == ["Send a new code", "Use another email"]
    assert codes() == [EMAIL]


@pytest.mark.parametrize("form", ["{0}{1}", "{0} {1}", "{0}-{1}", "The code is {0}{1}."])
def test_the_code_logs_in(code_sent, newest_code, form):
    code = newest_code()
    answer = code_sent.write(form.format(code[:3], code[3:]))
    assert answer == "You are logged in now.\n\nYou have no visits planned."


def test_an_address_sent_with_the_wish_is_used_at_once(phone, client, ai, codes):
    ai.script = [calls("show_bookings")]
    assert "We sent a code" in phone.write(f"Show my bookings, I am {EMAIL}")
    assert codes() == [EMAIL]
    assert EMAIL not in ai.seen


def test_a_wrong_code_can_be_tried_again(code_sent, newest_code):
    code = newest_code()
    wrong = f"{(int(code) + 1) % 1_000_000:06d}"
    assert code_sent.write(wrong).startswith("This code is wrong or has expired.")
    assert "You are logged in now." in code_sent.write(code)


def test_numbers_that_are_no_code_cost_no_attempt(code_sent, newest_code):
    """Six wrong codes would block even the right one."""
    for message in ("12345", "1234567", "12 34", "98765 00001", "1", "000"):
        assert "The code has 6 digits." in code_sent.write(message)
    assert "You are logged in now." in code_sent.write(newest_code())


def test_another_address_gets_a_code_too(code_sent, codes, newest_code):
    code_sent.write("Sorry, other@example.com")
    assert codes() == [EMAIL, "other@example.com"]
    assert "You are logged in now." in code_sent.write(newest_code())


def test_the_button_for_another_address(code_sent, codes):
    assert "send me your email address" in code_sent.tap("Use another email")
    code_sent.write("other@example.com")
    assert codes() == [EMAIL, "other@example.com"]


def test_a_new_code_goes_to_the_same_address(code_sent, codes, minutes_later):
    assert "once a minute" in code_sent.tap("Send a new code")
    assert codes() == [EMAIL]  # It was too soon.
    minutes_later()
    code_sent.tap("Send a new code")
    assert codes() == [EMAIL, EMAIL]


def test_an_invalid_address_can_be_corrected(asked, codes):
    for wrong in ("name@example", "name@", "a@b.c"):
        assert "Please enter a valid email address" in asked.write(wrong)
    assert codes() == []
    assert "We sent a code" in asked.write(EMAIL)


def test_too_many_attempts_are_explained(asked, codes):
    for number in range(10):
        asked.write(f"person{number}@example.com")
    assert "Too many attempts. Please try again in" in asked.write(EMAIL)
    assert EMAIL not in codes()


def test_who_is_logged_in_is_not_asked(phone, known):
    phone.write("hi")
    phone.tap("More")
    old = phone.screen
    assert phone._send("Log in", "login") == "You are already logged in."
    assert phone._send("Send a new code", "again") == "You are already logged in."
    assert "Log out" in [choice.title for choice in old.choices]


@pytest.mark.parametrize("message", ["Why do you need it", "What does it cost?"])
def test_other_messages_are_answered_and_the_question_stays(code_sent, ai, message):
    ai.script = [says("Good question.")]
    assert code_sent.write(message) == (
        "Good question.\n\nPlease send me the 6 digits from the email."
    )


def test_codes_and_addresses_never_reach_the_ai(phone, client, ai, newest_code, caplog):
    """Not even when they come at a time when nobody expects them."""
    ai.script = [says("Hello."), says("Hello."), calls("log_in"), says("You are welcome.")]
    phone.write(f"I am {EMAIL}")
    phone.write("123456")
    phone.write("log me in")
    phone.write(EMAIL)
    code = newest_code()
    phone.write(code)
    phone.write("thank you very much")
    for secret in (EMAIL, "123456", code):
        assert secret not in ai.seen
        assert secret not in caplog.text


def test_a_login_survives_a_restart(code_sent, newest_code, new_conversation):
    code_sent.write(newest_code())
    code_sent.conversation = new_conversation()
    code_sent.write("hi")
    assert code_sent.tap("My bookings") == "You have no visits planned."


def test_every_customer_has_a_login_of_their_own(code_sent, newest_code):
    code_sent.write(newest_code())
    other = Phone(code_sent.conversation, customer="IN.2")
    other.write("hi")
    assert "Please log in first." in other.tap("My bookings")


def test_logging_out_ends_the_login_everywhere(phone, known, client, ai):
    ai.script = [calls("log_out")]
    assert phone.write("please log me out") == "You are logged out."
    assert client.get("/api/v1/me", headers=known).status_code == 401


def test_every_customer_has_limits_of_their_own(asked, newest_code, monkeypatch):
    """Otherwise a few customers would use up the limits of all others."""
    http, sent = asked.conversation._backend._http, []
    real = http.request

    def request(method, url, *, headers=None, **more):
        sent.append((url.removeprefix("/api/v1"), (headers or {}).get("X-Forwarded-For")))
        return real(method, url, headers=headers, **more)

    monkeypatch.setattr(http, "request", request)
    asked.write(EMAIL)
    asked.write(newest_code())
    other = Phone(asked.conversation, customer="IN.2")
    other.write("hi")
    other.tap("My bookings")
    other.write("other@example.com")
    [first, second, third] = [(path, who) for path, who in sent if who]
    assert (first[0], second[0], third[0]) == ("/me/login-code", "/me/login", "/me/login-code")
    assert first[1] == second[1] != third[1]
    assert first[1].startswith("whatsapp-")
    assert "IN.1" not in first[1]  # It ends up in the log of the backend.


# The database


def test_a_login_is_found_again(logins):
    logins.save("IN.1", "token-1", IN_30_DAYS)
    logins.save("IN.2", "token-2", IN_30_DAYS)
    logins.save("IN.1", "token-3", IN_30_DAYS)
    assert [logins.get(f"IN.{n}") for n in (1, 2, 3)] == ["token-3", "token-2", None]
    logins.delete("IN.1")
    assert (logins.get("IN.1"), logins.get("IN.2")) == (None, "token-2")


def test_an_old_login_does_not_count_and_is_removed(logins, db):
    logins.save("IN.1", "token-1", datetime.now(UTC) - timedelta(seconds=1))
    assert logins.get("IN.1") is None
    logins.save("IN.2", "token-2", IN_30_DAYS)
    assert db.scalar(text("SELECT count(*) FROM whatsapp_logins")) == 1


def test_the_database_alone_gives_nothing_away(logins, db):
    logins.save("IN.1", "token-1", IN_30_DAYS)
    [row] = db.execute(text("SELECT customer, token FROM whatsapp_logins")).all()
    assert re.fullmatch("[0-9a-f]{64}", row.customer)
    assert b"token-1" not in bytes(row.token)


def test_the_row_of_somebody_else_cannot_be_used(logins, db):
    """Each token has a key of its own, so copying it to another customer does not log them in."""
    logins.save("IN.1", "token-1", IN_30_DAYS)
    [row] = db.execute(text("SELECT customer, token FROM whatsapp_logins")).all()
    logins.save("IN.2", "token-2", IN_30_DAYS)
    db.execute(
        text("UPDATE whatsapp_logins SET token = :token WHERE customer <> :customer"),
        {"token": row.token, "customer": row.customer},
    )
    db.commit()
    assert logins.get("IN.1") == "token-1"
    with pytest.raises(BackendUnavailable, match="^database: "):
        logins.get("IN.2")
