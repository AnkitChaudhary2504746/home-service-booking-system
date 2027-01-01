"""Customers who log in with an emailed code."""

import re
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.modules.accounts.models import CustomerLogin
from app.modules.bookings.models import Booking
from tests.helpers import ADMIN, MONDAY, TUESDAY, period

ME = "/api/v1/me"
EMAIL = "customer@example.com"
PROFILE = {
    "name": "New Person",
    "mobile_number": "+91 98765 00009",
    "address": "9 Example Street, Ahmedabad",
}
VISIT = {"issue_description": "The tap is leaking.", "starts_at": f"{MONDAY}T10:00:00"}


@pytest.fixture(autouse=True)
def working_provider(provider, set_hours):
    set_hours(provider, period("monday", "09:00", "13:00"), period("tuesday", "09:00", "13:00"))
    return provider


@pytest.fixture
def ask_code(client, emails):
    """Ask for a login code and read it from the emails, like a customer would."""

    def _ask(email=EMAIL):
        before = len(emails())
        response = client.post(f"{ME}/login-code", json={"email": email})
        assert response.status_code == 202
        new = emails()[before:]
        return re.search(r"code is (\d{6})", new[0]["body"]).group(1) if new else None

    return _ask


@pytest.fixture
def enter_code(client):
    def _enter(code, email=EMAIL):
        return client.post(f"{ME}/login", json={"email": email, "code": code})

    return _enter


@pytest.fixture
def log_in(ask_code, enter_code):
    def _log_in(email=EMAIL):
        response = enter_code(ask_code(email), email)
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return _log_in


@pytest.fixture
def let_time_pass(db):
    def _pass(**time):
        step = timedelta(**time)
        db.execute(
            update(CustomerLogin).values(
                created_at=CustomerLogin.created_at - step,
                code_expires_at=CustomerLogin.code_expires_at - step,
                token_expires_at=CustomerLogin.token_expires_at - step,
            )
        )
        db.commit()

    return _pass


def wrong(code):
    return f"{(int(code) + 1) % 1_000_000:06d}"


def references(client, login, period="upcoming"):
    response = client.get(f"{ME}/bookings", params={"period": period}, headers=login)
    assert response.status_code == 200, response.text
    assert response.json()["total"] == len(response.json()["items"])
    return [booking["reference"] for booking in response.json()["items"]]


# Logging in


def test_a_new_customer_registers(client, log_in):
    login = log_in("new@example.com")
    assert client.get(ME, headers=login).json() == {"email": "new@example.com", "profile": None}
    assert references(client, login) == []

    saved = client.put(f"{ME}/profile", json=PROFILE, headers=login)

    assert saved.status_code == 200
    assert saved.json()["profile"] == {**PROFILE, "mobile_number": "+919876500009"}
    assert client.get(ME, headers=login).json() == saved.json()
    [customer] = client.get(f"{ADMIN}/customers").json()["items"]
    assert (customer["name"], customer["email"]) == ("New Person", "new@example.com")


def test_somebody_who_booked_before_is_known(client, book, log_in):
    book()
    # People type the same address in different ways.
    account = client.get(ME, headers=log_in("Customer@Example.com")).json()
    assert account["email"] == EMAIL
    assert account["profile"]["name"] == "Test Customer"


def test_changing_details_does_not_change_bookings_or_the_email(client, book, log_in):
    booking = book()
    login = log_in()
    assert client.put(f"{ME}/profile", json=PROFILE, headers=login).status_code == 200
    refused = client.put(f"{ME}/profile", json={**PROFILE, "email": "x@example.com"}, headers=login)
    assert refused.status_code == 422

    mine = client.get(f"{ME}/bookings/{booking['reference']}", headers=login).json()
    assert mine["contact_name"] == booking["contact_name"]
    assert mine["address"] == booking["address"]


def test_code_works_once(ask_code, enter_code):
    code = ask_code()
    assert enter_code(code).status_code == 200
    assert enter_code(code).status_code == 403


def test_code_belongs_to_one_address(ask_code, enter_code):
    code = ask_code()
    assert enter_code(code, "other@example.com").status_code == 403
    assert enter_code(code).status_code == 200


def test_five_wrong_attempts_block_the_code(ask_code, enter_code):
    code = ask_code()
    for _ in range(5):
        assert enter_code(wrong(code)).status_code == 403
    assert enter_code(code).status_code == 403


def test_code_expires(ask_code, enter_code, let_time_pass):
    code = ask_code()
    let_time_pass(minutes=11)
    assert enter_code(code).status_code == 403


def test_number_of_codes_is_limited(ask_code, let_time_pass):
    assert ask_code()
    assert ask_code() is None
    for _ in range(4):
        let_time_pass(minutes=2)
        assert ask_code()
    let_time_pass(minutes=2)
    assert ask_code() is None
    let_time_pass(hours=1)
    assert ask_code()


def test_login_ends_after_a_month_or_on_request(client, log_in, let_time_pass):
    first = log_in()
    assert client.post(f"{ME}/logout", headers=first).status_code == 204
    assert client.get(ME, headers=first).status_code == 401

    let_time_pass(minutes=2)
    second = log_in()
    let_time_pass(days=29)
    assert client.get(ME, headers=second).status_code == 200
    let_time_pass(days=2)
    assert client.get(ME, headers=second).status_code == 401


def test_only_hashes_are_stored(db, ask_code, enter_code):
    code = ask_code()
    token = enter_code(code).json()["access_token"]
    login = db.scalars(select(CustomerLogin)).one()
    assert code != login.code_hash
    assert token != login.token_hash


# Booking


@pytest.fixture
def form(service):
    return {**PROFILE, **VISIT, "service_id": service["id"]}


def test_a_new_customer_books_and_is_registered(client, form, log_in, emails):
    login = log_in("new@example.com")

    response = client.post(f"{ME}/bookings", json=form, headers=login)

    assert response.status_code == 201, response.text
    assert response.json()["status"] == "confirmed"
    assert references(client, login) == [response.json()["reference"]]
    assert client.get(ME, headers=login).json()["profile"]["name"] == PROFILE["name"]
    [confirmation] = emails(booking_reference=response.json()["reference"])
    assert confirmation["recipient"] == "new@example.com"


def test_a_visit_at_another_address_keeps_the_details_of_the_account(client, form, log_in):
    login = log_in()
    client.put(f"{ME}/profile", json=PROFILE, headers=login)

    booked = client.post(
        f"{ME}/bookings", json={**form, "address": "1 Parents Street"}, headers=login
    )

    assert booked.json()["address"] == "1 Parents Street"
    assert client.get(ME, headers=login).json()["profile"]["address"] == PROFILE["address"]


def test_nobody_can_book_with_the_email_of_somebody_else(client, form, log_in):
    other = {**form, "email": "victim@example.com"}

    response = client.post(f"{ME}/bookings", json=other, headers=log_in())

    assert response.status_code == 422
    assert client.get(f"{ADMIN}/bookings").json()["total"] == 0


def test_there_is_no_way_to_book_without_an_account(client, form, booking_form):
    old_address = client.post("/api/v1/bookings", json=booking_form)
    assert old_address.status_code in {404, 405}
    assert client.post(f"{ME}/bookings", json=form).status_code == 401
    assert client.post(f"{ME}/bookings", json=booking_form).status_code == 422
    assert client.get(f"{ADMIN}/bookings").json()["total"] == 0


def test_after_logging_out_nothing_can_be_booked(client, form, log_in):
    login = log_in()
    client.post(f"{ME}/logout", headers=login)
    assert client.post(f"{ME}/bookings", json=form, headers=login).status_code == 401


def test_a_taken_time_offers_others(client, form, book, log_in):
    book(starts_at=VISIT["starts_at"], email="faster@example.com")
    response = client.post(f"{ME}/bookings", json=form, headers=log_in())
    assert response.status_code == 409
    assert response.json()["suggested_times"]


# Bookings


def test_all_bookings_of_the_customer_and_nobody_else(client, book, log_in):
    later = book(starts_at=f"{TUESDAY}T09:00:00")
    sooner = book(starts_at=f"{MONDAY}T09:00:00")
    cancelled = book(starts_at=f"{MONDAY}T11:00:00")
    other = book(starts_at=f"{TUESDAY}T11:00:00", email="other@example.com")
    login = log_in()
    cancel = f"{ME}/bookings/{cancelled['reference']}/cancel"
    assert client.post(cancel, json={"reason": ""}, headers=login).status_code == 200

    assert references(client, login) == [sooner["reference"], later["reference"]]
    assert references(client, login, "past") == [cancelled["reference"]]
    assert other["reference"] in references(client, log_in("other@example.com"))


def test_a_visit_that_is_over_is_in_the_past(client, db, book, log_in):
    booking = book()
    yesterday = datetime.now(UTC) - timedelta(days=1)
    db.execute(update(Booking).values(starts_at=yesterday, ends_at=yesterday + timedelta(hours=1)))
    db.commit()
    login = log_in()
    assert references(client, login) == []
    assert references(client, login, "past") == [booking["reference"]]


def test_bookings_come_in_pages(client, book, log_in):
    for hour in ("09", "10", "11"):
        book(starts_at=f"{MONDAY}T{hour}:00:00")
    page = client.get(f"{ME}/bookings", params={"limit": 2, "offset": 2}, headers=log_in()).json()
    assert page["total"] == 3
    assert len(page["items"]) == 1


def test_move_and_cancel(client, book, log_in, emails):
    booking = book()
    login = log_in()
    url = f"{ME}/bookings/{booking['reference']}"

    moved = client.post(
        f"{url}/reschedule", json={"starts_at": f"{TUESDAY}T10:00:00"}, headers=login
    )
    assert moved.status_code == 200
    assert moved.json()["starts_at"].startswith(f"{TUESDAY}T10:00")

    cancelled = client.post(f"{url}/cancel", json={"reason": "It is fixed"}, headers=login)
    assert cancelled.json()["status"] == "cancelled"
    assert "provider" not in cancelled.json()
    assert [e["kind"] for e in emails(booking_reference=booking["reference"])] == [
        "booking_created",
        "booking_rescheduled",
        "booking_cancelled",
    ]


def test_the_notice_period_also_counts_after_a_login(client, book, log_in):
    booking = book()
    client.patch(f"{ADMIN}/settings", json={"customer_change_notice_minutes": 43_200})
    url = f"{ME}/bookings/{booking['reference']}/cancel"
    assert client.post(url, json={}, headers=log_in()).status_code == 409


ENDPOINTS = [
    ("GET", "", None),
    ("POST", "/logout", None),
    ("PUT", "/profile", PROFILE),
    ("GET", "/bookings", None),
    ("POST", "/bookings", {**PROFILE, **VISIT, "service_id": 1}),
    ("GET", "/bookings/{reference}", None),
    ("GET", "/bookings/{reference}/available-days", None),
    ("POST", "/bookings/{reference}/reschedule", {"starts_at": f"{TUESDAY}T10:00:00"}),
    ("POST", "/bookings/{reference}/cancel", {}),
]


@pytest.mark.parametrize(("method", "path", "body"), ENDPOINTS)
def test_nothing_works_without_a_login(client, book, method, path, body):
    url = ME + path.format(reference=book()["reference"])
    for headers in ({}, {"Authorization": "Bearer wrong"}):
        response = client.request(method, url, json=body, headers=headers)
        assert response.status_code == 401
        assert response.json() == {"detail": "Please log in"}


@pytest.mark.parametrize(("method", "path", "body"), ENDPOINTS[5:])
def test_somebody_elses_booking_looks_like_it_does_not_exist(
    client, book, log_in, method, path, body
):
    theirs = book(email="other@example.com")
    book(starts_at=f"{TUESDAY}T11:00:00")
    login = log_in()
    for reference in (theirs["reference"], "BK-2026-99999"):
        response = client.request(
            method, ME + path.format(reference=reference), json=body, headers=login
        )
        assert (response.status_code, response.json()) == (404, {"detail": "Booking not found"})
    [unchanged] = client.get(f"{ADMIN}/bookings", params={"search": theirs["reference"]}).json()[
        "items"
    ]
    assert unchanged["status"] == "confirmed"


def test_staff_cannot_take_over_the_account_of_a_customer(client, book, log_in):
    """By changing the email, logging in with it, and changing it back."""
    booking = book()
    [customer] = client.get(f"{ADMIN}/customers").json()["items"]
    own_address = {"email": "staff@example.com"}
    assert client.patch(f"{ADMIN}/customers/{customer['id']}", json=own_address).status_code == 422

    login = log_in("staff@example.com")

    assert references(client, login) == []
    assert client.get(f"{ME}/bookings/{booking['reference']}", headers=login).status_code == 404


def test_a_login_does_not_open_the_admin_side(visitor, log_in):
    assert visitor.get(f"{ADMIN}/bookings", headers=log_in()).status_code == 401


def test_the_api_says_whether_a_visit_can_still_be_changed(client, book, log_in):
    booked = book()
    assert booked["can_change"] is True
    headers = log_in()
    url = f"/api/v1/me/bookings/{booked['reference']}"

    client.patch(f"{ADMIN}/settings", json={"customer_change_notice_minutes": 43_200})
    assert client.get(url, headers=headers).json()["can_change"] is False

    client.patch(f"{ADMIN}/settings", json={"customer_change_notice_minutes": 0})
    client.post(f"{url}/cancel", json={"reason": ""}, headers=headers)
    assert client.get(url, headers=headers).json()["can_change"] is False
