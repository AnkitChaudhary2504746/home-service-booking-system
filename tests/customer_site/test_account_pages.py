"""Logging in, the list of bookings and the customer's own details."""

import pytest
from sqlalchemy import update
from starlette.applications import Starlette
from starlette.testclient import TestClient

from app.modules.customers.models import Customer
from customer_site import login_cookie
from tests.customer_site.visitor import (
    EMAIL,
    book_visit,
    bookings,
    choose_monday,
    click,
    emailed_code,
    go_to,
    links,
    log_in,
    text,
)
from tests.helpers import ADMIN, MONDAY, TUESDAY


def test_all_bookings_are_shown_after_a_login(page, client, booking_form):
    for start in (f"{MONDAY}T09:00:00", f"{TUESDAY}T10:00:00"):
        client.post(f"{ADMIN}/bookings", json={**booking_form, "starts_at": start})
    other = {**booking_form, "email": "other@example.com", "starts_at": f"{MONDAY}T11:00:00"}
    theirs = client.post(f"{ADMIN}/bookings", json=other).json()
    assert links(page) == ["Book a visit", "Log in"]

    log_in(page, client)

    shown = text(page)
    assert "Hello, Test Customer" in shown
    assert "Coming up (2)" in shown
    assert theirs["reference"] not in shown
    assert links(page)[:3] == ["Book a visit", "My bookings", "My details"]


def test_a_cancelled_booking_moves_to_the_past(page, client):
    book_visit(page, client)
    log_in(page, client)
    click(page, "Open BK-")
    page.pills(key="change_kind").set_value("cancel").run()
    click(page, "Cancel my visit")
    click(page, "All bookings")

    assert "You have no visits planned." in text(page)
    assert "Past and cancelled (1)" in text(page)


def test_long_lists_can_be_extended(page, client, booking_form, provider, set_hours):
    for hour in range(8, 20):
        set_hours(provider, {"weekday": "monday", "start_time": "08:00", "end_time": "21:00"})
        form = {**booking_form, "starts_at": f"{MONDAY}T{hour:02}:00:00"}
        assert client.post(f"{ADMIN}/bookings", json=form).status_code == 201
    log_in(page, client)
    assert len([b for b in page.button if b.label.startswith("Open BK-")]) == 10
    click(page, "Show more")
    assert len([b for b in page.button if b.label.startswith("Open BK-")]) == 12


def test_a_new_customer_registers_and_books(page, client):
    log_in(page, client, "New@Example.com")
    assert "Welcome! Who are you?" in text(page)

    page.text_input(key="profile_name").set_value("New Person")
    page.text_input(key="profile_mobile_number").set_value("12")
    page.text_input(key="profile_address").set_value("9 Example Street")
    click(page, "Create my account")
    assert "Please enter the 10 digits after +91." in text(page)
    page.text_input(key="profile_mobile_number").set_value("+91 98765 00009")
    click(page, "Create my account")
    assert "Hello, New Person" in text(page)
    assert "You have no visits planned." in text(page)

    go_to(page, "Book a visit")
    click(page, "Choose Tap repair")
    choose_monday(page, "09:30")
    # Their details are known, so they only check them.
    assert "New Person" in text(page)
    assert "9 Example Street" in text(page)
    assert "book_name" not in [field.key for field in page.text_input]
    page.text_area(key="book_issue_description").set_value("The tap is leaking.")
    click(page, "Book this visit")
    click(page, "See my bookings")
    assert "Coming up (1)" in text(page)
    assert bookings(client)[0]["customer"]["email"] == "new@example.com"


def test_the_first_booking_also_registers(page, client):
    log_in(page, client, "new@example.com")
    go_to(page, "Book a visit")
    click(page, "Choose Tap repair")
    choose_monday(page, "09:30")
    page.text_input(key="book_name").set_value("New Person")
    page.text_input(key="book_mobile_number").set_value("+91 98765 00009")
    page.text_input(key="book_address").set_value("9 Example Street")
    page.text_area(key="book_issue_description").set_value("The tap is leaking.")
    click(page, "Book this visit")
    click(page, "See my bookings")
    assert "Hello, New Person" in text(page)


def test_changed_details_are_used_for_the_next_booking(page, client, book):
    book()
    log_in(page, client)
    go_to(page, "Book a visit")
    click(page, "Choose Tap repair")
    choose_monday(page, "11:00")
    go_to(page, "My details")
    page.text_input(key="profile_address").set_value("77 Moved Street")
    click(page, "Save")
    assert "Your details are saved." in text(page)
    assert page.text_input(key="profile_address").value == "77 Moved Street"

    go_to(page, "Book a visit")
    assert "77 Moved Street" in text(page)
    assert "11:00 AM" in text(page)  # what they chose before is still there


def test_login_survives_a_reload_and_ends_everywhere(open_tab, client, cookies, book):
    book()
    first = open_tab()
    log_in(first, client)
    assert cookies["token"]

    reloaded = open_tab()
    assert "My bookings" in links(reloaded)

    go_to(first, "My details")
    click(first, "Log out")
    assert cookies["token"] is None
    assert links(first)[:2] == ["Book a visit", "Log in"]
    assert "Test Customer" not in text(first)

    # The other tab still thinks it is logged in, but the backend no longer agrees.
    go_to(reloaded, "My bookings")
    assert "Your login has ended." in text(reloaded)
    assert "Log in" in links(reloaded)


def test_an_old_cookie_is_ignored(open_tab, cookies):
    cookies["token"] = "x" * 43
    assert "Log in" in links(open_tab())


def test_wrong_codes_and_addresses(page, client):
    go_to(page, "Log in")
    page.text_input(key="login_email").set_value("nonsense")
    click(page, "Email me a code")
    assert "Please enter a valid email address" in text(page)

    page.text_input(key="login_email").set_value(EMAIL)
    click(page, "Email me a code")
    code = emailed_code(client)
    page.text_input(key="login_code").set_value("000000" if code != "000000" else "111111")
    click(page, "Log in")
    assert "wrong or has expired" in text(page)
    page.text_input(key="login_code").set_value(f"{code[:3]} {code[3:]}")
    click(page, "Log in")
    assert "Welcome! Who are you?" in text(page)


def test_names_cannot_inject_code(page, client, db, book):
    """The API refuses such a name today. One from before could still be in the database."""
    book()
    db.execute(update(Customer).values(name="<img src=x onerror=alert(1)>"))
    db.commit()
    log_in(page, client)
    assert "<img" not in text(page)
    assert "Hello, &lt;img" in text(page)


# The login cookie


@pytest.fixture
def site():
    return TestClient(Starlette(routes=login_cookie.routes), base_url="https://site.example")


HERE = {"Origin": "https://site.example"}


def test_the_cookie_is_safe_and_can_be_removed(site):
    response = site.post("/login-cookie", content="t" * 43, headers=HERE)
    assert response.status_code == 204
    cookie = response.headers["set-cookie"].lower()
    assert all(part in cookie for part in ("httponly", "samesite=strict", "secure"))
    assert site.cookies["customer_login"] == "t" * 43

    assert site.delete("/login-cookie", headers=HERE).status_code == 204
    assert "customer_login" not in site.cookies


@pytest.mark.parametrize("headers", [{}, {"Origin": "https://evil.example"}, {"Origin": "null"}])
def test_other_websites_cannot_change_the_login(site, headers):
    assert site.post("/login-cookie", content="t" * 43, headers=headers).status_code == 403
    assert site.delete("/login-cookie", headers=headers).status_code == 403


def test_the_cookie_is_not_a_place_to_store_things(site):
    assert site.post("/login-cookie", content="x" * 5000, headers=HERE).status_code == 422


def test_the_admin_sees_login_codes_as_emails_without_a_booking(page, client):
    log_in(page, client)
    [email] = client.get(f"{ADMIN}/emails").json()["items"]
    assert (email["kind"], email["booking_reference"]) == ("login_code", "")
