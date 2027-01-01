"""The customer's own details, the menu and the contact details on WhatsApp, with the real API."""

import pytest

from tests.assistant.conftest import PROFILE
from tests.assistant.fakes import says
from tests.helpers import ADMIN, MONDAY


@pytest.fixture
def profile(client, known):
    return lambda: client.get("/api/v1/me", headers=known).json()["profile"]


def open_details(phone):
    phone.write("hi")
    phone.tap("More")
    return phone.tap("My details")


def test_the_details_are_shown(phone, known):
    shown = open_details(phone)
    for value in (*PROFILE.values(), "customer@example.com"):
        assert value in shown


@pytest.mark.parametrize(
    ("button", "typed", "field", "saved"),
    [
        ("Change name", "New Name", "name", "New Name"),
        ("Change number", "098765 00009", "mobile_number", "+919876500009"),
        ("Change address", "9 New Street,\nSurat", "address", "9 New Street, Surat"),
    ],
)
def test_one_detail_is_changed(phone, profile, button, typed, field, saved):
    open_details(phone)
    phone.tap(button)
    assert "Your details are saved." in phone.write(typed)
    assert profile() == {**PROFILE, field: saved}


def test_a_mistake_is_not_saved(phone, profile):
    open_details(phone)
    phone.tap("Change number")
    assert "Please enter the 10 digits after +91." in phone.write("98765")
    assert profile() == PROFILE


def test_a_new_customer_is_asked_for_everything_once(phone, log_in, client):
    headers = log_in()
    assert open_details(phone).startswith("Welcome! Please tell me who you are.")
    phone.write("New Person")
    phone.tap("Use this number")
    assert client.get("/api/v1/me", headers=headers).json()["profile"] is None
    assert "Your details are saved." in phone.write("9 Example Street")
    assert client.get("/api/v1/me", headers=headers).json()["profile"]["name"] == "New Person"


def test_a_visit_that_is_being_booked_gets_the_new_details(at_summary):
    open_details(at_summary)
    at_summary.tap("Change address")
    at_summary.write("9 New Street, Surat")
    assert "9 New Street, Surat" in at_summary._send("?", "visit")


def test_details_need_a_login(phone, working, newest_code, log_in):
    assert "Please log in first." in open_details(phone)
    phone.write("customer@example.com")
    assert "Please tell me who you are." in phone.write(newest_code())


# The menu


@pytest.mark.parametrize("words", ["hi", "Hello!", "MENU", "Namaste 🙏", "नमस्ते", "good morning"])
def test_a_greeting_gets_the_menu_without_the_ai(phone, client, words):
    client.patch(
        f"{ADMIN}/settings", json={"company_name": "Fix & Co", "booking_intro": "We help."}
    )
    assert phone.write(words).startswith("Hello! This is *Fix & Co*. We help.")
    assert phone.titles == ["Book a visit", "My bookings", "More"]


def test_log_in_and_log_out_from_the_menu(phone, client, newest_code):
    phone.write("hi")
    phone.tap("More")
    assert phone.titles == ["My details", "Log in", "Contact us"]
    phone.tap("Log in")
    phone.write("customer@example.com")
    assert phone.write(newest_code()).startswith("You are logged in now.\n\nHello!")
    phone.tap("More")
    assert phone.titles == ["My details", "Log out", "Contact us"]
    assert phone.tap("Log out") == "You are logged out."
    phone.tap("My bookings")
    assert phone.screen.asks == "email"


def test_logging_out_forgets_the_visit_that_was_being_booked(at_summary):
    summary = at_summary.screen
    at_summary._send("Log out", "logout")
    assert "does not work any more" in at_summary.tap("Book this visit", summary)


@pytest.mark.parametrize(
    ("settings", "shown"),
    [
        (
            {"contact_phone": "+91 79 1234 5678", "contact_email": ""},
            "You can reach us here:\nPhone: +91 79 1234 5678",
        ),
        ({"contact_phone": "", "contact_email": ""}, "Sorry, we have no contact details here yet."),
    ],
)
def test_contact(phone, client, settings, shown):
    assert client.patch(f"{ADMIN}/settings", json=settings).status_code == 200
    phone.write("hi")
    phone.tap("More")
    assert phone.tap("Contact us") == shown


def test_stop_only_stops_what_was_started(phone, working, ai):
    phone.write("hi")
    phone.tap("Book a visit")
    phone.tap("Tap repair")
    assert phone.write("stop") == "Okay, I have stopped. Nothing was booked or changed."
    ai.script = [says("What do you want to stop?")]
    assert phone.write("stop") == "What do you want to stop?"


def test_the_admin_sees_who_booked(at_summary, client):
    at_summary.tap("Book this visit")
    [booking] = client.get(f"{ADMIN}/bookings", params={"date_from": str(MONDAY)}).json()["items"]
    assert booking["customer"]["email"] == "customer@example.com"
