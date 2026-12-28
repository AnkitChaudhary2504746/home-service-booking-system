from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from customer_site import api, login_cookie
from tests.customer_site.visitor import click, emailed_code, go_to, log_in
from tests.helpers import MONDAY, period

SCRIPT = Path(__file__).resolve().parents[2] / "customer_site" / "main.py"
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


@pytest.fixture
def cookies(monkeypatch):
    """The login cookie of the visitor's browser."""
    jar = {}
    monkeypatch.setattr(login_cookie, "read", lambda: jar.get("token"))
    monkeypatch.setattr(login_cookie, "write", lambda token: jar.update(token=token))
    return jar


@pytest.fixture
def open_tab(client, monkeypatch, provider, set_hours, cookies):
    """Opens the page in a browser tab. Its calls go to the app under test, not to a server."""
    set_hours(provider, *[period(day, "09:00", "12:00") for day in DAYS])
    monkeypatch.setattr(api, "get_client", lambda: client)
    # Streamlit's test tool has no real connection, so it does not know an address.
    monkeypatch.setattr(api, "_visitor_address", lambda: None)
    return lambda: AppTest.from_file(str(SCRIPT), default_timeout=60).run()


@pytest.fixture
def page(open_tab):
    return open_tab()


@pytest.fixture
def book_leaking_tap(page, book):
    """Booked on the phone. `page` comes first, because it also gives the provider some hours."""
    return lambda: book(starts_at=f"{MONDAY}T09:30", issue_description="The tap is leaking.")


@pytest.fixture
def code_page(page, book_leaking_tap):
    """A booked visit, and a code to open only this one on its way."""
    reference = book_leaking_tap()["reference"]
    go_to(page, "Log in")
    go_to(page, "Open one booking with its Booking ID instead")
    page.text_input(key="one_reference").set_value(reference)
    page.text_input(key="one_email").set_value("customer@example.com")
    click(page, "Email me a code")
    return page


@pytest.fixture(params=["with the Booking ID", "after a login"])
def my_booking(request, client):
    """One open booking. Moving and cancelling must work the same both ways."""
    if request.param == "with the Booking ID":
        page = request.getfixturevalue("code_page")
        page.text_input(key="one_code").set_value(emailed_code(client, "access_code"))
        click(page, "Open my booking")
    else:
        page = request.getfixturevalue("page")
        request.getfixturevalue("book_leaking_tap")()
        log_in(page, client)
        click(page, "Open BK-")
    return page
