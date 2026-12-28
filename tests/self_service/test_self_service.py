import re
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, select, update

from app.core.rate_limits import VisitorRequests
from app.modules.bookings.models import Booking
from app.modules.self_service.models import BookingAccess
from tests.helpers import ADMIN, MONDAY, TUESDAY, period

EMAIL = "customer@example.com"


@pytest.fixture(autouse=True)
def working_provider(provider, set_hours):
    set_hours(provider, period("monday", "09:00", "13:00"), period("tuesday", "09:00", "13:00"))
    return provider


@pytest.fixture
def booking(book):
    return book()


def url(booking, action=""):
    return f"/api/v1/bookings/{booking['reference']}{action}"


@pytest.fixture
def ask_code(client, emails):
    """Ask for a code and read it from the emails, like a customer would."""

    def _ask(booking, email=EMAIL):
        before = len(emails(booking_reference=booking["reference"]))
        response = client.post(url(booking, "/access-code"), json={"email": email})
        assert response.status_code == 202
        new = emails(booking_reference=booking["reference"])[before:]
        return re.search(r"code is (\d{6})", new[0]["body"]).group(1) if new else None

    return _ask


@pytest.fixture
def exchange(client):
    def _exchange(booking, code, email=EMAIL):
        return client.post(url(booking, "/access-token"), json={"email": email, "code": code})

    return _exchange


@pytest.fixture
def log_in(ask_code, exchange):
    def _log_in(booking):
        response = exchange(booking, ask_code(booking))
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return _log_in


@pytest.fixture
def let_time_pass(db):
    """Move every code and token into the past."""

    def _pass(**time):
        step = timedelta(**time)
        db.execute(
            update(BookingAccess).values(
                created_at=BookingAccess.created_at - step,
                code_expires_at=BookingAccess.code_expires_at - step,
                token_expires_at=BookingAccess.token_expires_at - step,
            )
        )
        db.commit()

    return _pass


def wrong(code):
    return f"{(int(code) + 1) % 1_000_000:06d}"


# The whole journey


def test_customer_can_view_move_and_cancel_after_verification(
    client, booking, log_in, emails, slots, service
):
    headers = log_in(booking)

    assert client.get(url(booking), headers=headers).json() == booking

    moved = client.post(
        url(booking, "/reschedule"), headers=headers, json={"starts_at": f"{TUESDAY}T09:00"}
    )
    assert moved.status_code == 200
    assert moved.json()["starts_at"] == f"{TUESDAY}T09:00:00+05:30"

    cancelled = client.post(url(booking, "/cancel"), headers=headers, json={"reason": "Fixed"})
    assert cancelled.json()["status"] == "cancelled"
    assert set(cancelled.json()) == set(booking)  # no provider, no internal history
    assert "09:00" in slots(service, TUESDAY)

    history = client.get(f"{ADMIN}/bookings/{booking['reference']}").json()["history"]
    assert [e["note"] for e in history] == ["", "By the customer", "By the customer: Fixed"]
    assert [e["kind"] for e in emails()] == [
        "booking_created",
        "access_code",
        "booking_rescheduled",
        "booking_cancelled",
    ]


# Codes


def test_answer_is_the_same_whether_or_not_the_details_match(client, booking, emails):
    def ask(reference, email):
        response = client.post(f"/api/v1/bookings/{reference}/access-code", json={"email": email})
        return response.status_code, response.json()

    right = ask(booking["reference"], EMAIL.upper())
    assert ask(booking["reference"], "stranger@example.com") == right
    assert ask("BK-2000-00001", EMAIL) == right
    assert [e["recipient"] for e in emails() if e["kind"] == "access_code"] == [EMAIL]


def test_code_works_only_once(booking, ask_code, exchange):
    code = ask_code(booking)

    assert exchange(booking, code).status_code == 200
    assert exchange(booking, code).status_code == 403


def test_five_wrong_attempts_block_the_code(booking, ask_code, exchange):
    code = ask_code(booking)
    for _ in range(5):
        assert exchange(booking, wrong(code)).status_code == 403

    assert exchange(booking, code).status_code == 403


def test_a_stranger_cannot_use_or_block_the_code(booking, ask_code, exchange):
    code = ask_code(booking)
    for _ in range(6):
        assert exchange(booking, code, email="stranger@example.com").status_code == 403

    assert exchange(booking, code).status_code == 200


def test_code_expires(booking, ask_code, exchange, let_time_pass):
    code = ask_code(booking)
    let_time_pass(minutes=11)

    assert exchange(booking, code).status_code == 403


def test_new_code_replaces_the_old_one(booking, ask_code, exchange, let_time_pass):
    old = ask_code(booking)
    let_time_pass(minutes=2)
    new = ask_code(booking)

    if old != new:
        assert exchange(booking, old).status_code == 403
    assert exchange(booking, new).status_code == 200


def test_number_of_codes_is_limited(db, booking, ask_code, let_time_pass):
    """This limit is for the booking, whoever asks. So here, each code has another visitor."""
    for _ in range(5):
        assert ask_code(booking)
        assert ask_code(booking) is None  # less than a minute later
        let_time_pass(minutes=2)
        db.execute(delete(VisitorRequests))

    assert ask_code(booking) is None  # five within the hour
    let_time_pass(hours=1)
    assert ask_code(booking)


@pytest.mark.parametrize("code", ["12345", "1234567", "abcdef", "", None])
def test_malformed_codes_are_rejected(booking, exchange, code):
    assert exchange(booking, code).status_code == 422


# Tokens


def test_no_access_without_a_valid_token(client, booking, log_in, let_time_pass):
    headers = log_in(booking)
    attempts = [
        ("GET", "", None),
        ("POST", "/reschedule", {"starts_at": f"{TUESDAY}T09:00"}),
        ("POST", "/cancel", {}),
    ]

    def statuses(headers):
        return {
            client.request(method, url(booking, action), headers=headers, json=body).status_code
            for method, action, body in attempts
        }

    assert statuses({}) == {401}
    assert statuses({"Authorization": "Bearer wrong"}) == {401}
    let_time_pass(minutes=31)
    assert statuses(headers) == {401}
    detail = client.get(f"{ADMIN}/bookings/{booking['reference']}").json()
    assert len(detail["history"]) == 1


def test_token_opens_only_its_own_booking(client, booking, book, log_in):
    other = book(starts_at=f"{MONDAY}T12:00")

    assert client.get(url(other), headers=log_in(booking)).status_code == 401


def test_only_hashes_are_stored(db, booking, ask_code, exchange):
    code = ask_code(booking)
    token = exchange(booking, code).json()["access_token"]

    access = db.scalars(select(BookingAccess)).one()

    assert code not in access.code_hash
    assert token not in access.token_hash


# Rules for changes


def test_customers_cannot_change_a_booking_shortly_before_it_starts(client, booking, log_in):
    headers = log_in(booking)
    # The visit is less than a month away, so for this rule it starts soon.
    client.patch(f"{ADMIN}/settings", json={"customer_change_notice_minutes": 43_200})
    move = {"starts_at": f"{TUESDAY}T09:00"}

    refused = client.post(url(booking, "/cancel"), headers=headers, json={})
    assert refused.status_code == 409
    assert "43200 minutes" in refused.json()["detail"]
    assert client.post(url(booking, "/reschedule"), headers=headers, json=move).status_code == 409

    # The limit is a business setting.
    client.patch(f"{ADMIN}/settings", json={"customer_change_notice_minutes": 30})
    assert client.post(url(booking, "/reschedule"), headers=headers, json=move).status_code == 200


def test_admin_is_not_limited_by_the_notice_period(client, db, booking):
    soon = datetime.now(UTC) + timedelta(minutes=5)
    db.execute(update(Booking).values(starts_at=soon, ends_at=soon + timedelta(hours=1)))
    db.commit()

    response = client.post(
        f"{ADMIN}/bookings/{booking['reference']}/status", json={"status": "cancelled"}
    )

    assert response.status_code == 200


def test_customer_gets_suggestions_for_a_taken_time(client, booking, book, log_in):
    book(starts_at=f"{MONDAY}T12:00", email="other@example.com")

    response = client.post(
        url(booking, "/reschedule"),
        headers=log_in(booking),
        json={"starts_at": f"{MONDAY}T12:00"},
    )

    assert response.status_code == 409
    assert response.json()["suggested_times"]


def test_started_booking_cannot_be_cancelled_by_the_customer(client, booking, log_in, make_late):
    headers = log_in(booking)
    make_late(booking)
    client.post(f"{ADMIN}/bookings/{booking['reference']}/status", json={"status": "in_progress"})

    response = client.post(url(booking, "/cancel"), headers=headers, json={})

    assert response.status_code == 409
    assert "in_progress" in response.json()["detail"]
