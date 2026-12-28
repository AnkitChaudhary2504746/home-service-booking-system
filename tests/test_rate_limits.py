"""Limits per visitor on booking, logging in and emailed codes."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from app.core.rate_limits import (
    ADMIN_LOGIN,
    BOOK,
    SEND_CODE,
    TRY_CODE,
    VisitorRequests,
    hash_visitor,
)
from app.main import app
from tests.helpers import ADMIN, MONDAY, TUESDAY, period

BOOKINGS = "/api/v1/bookings"
MY_BOOKINGS = "/api/v1/me/bookings"
LOGIN_CODE = "/api/v1/me/login-code"
ACCESS_CODE = f"{BOOKINGS}/BK-2026-00001/access-code"


@pytest.fixture(autouse=True)
def working_provider(provider, set_hours):
    set_hours(provider, period("monday", "09:00", "22:00"), period("tuesday", "09:00", "22:00"))
    return provider


@pytest.fixture
def visitor_from(visitor):
    """Somebody who is not logged in, at an internet address of their own."""
    return lambda address: TestClient(app, client=(address, 50000))


@pytest.mark.parametrize(
    ("limit", "send"),
    [
        (SEND_CODE, lambda c, n: c.post(LOGIN_CODE, json={"email": f"c{n}@example.com"})),
        (SEND_CODE, lambda c, n: c.post(ACCESS_CODE, json={"email": f"c{n}@example.com"})),
        (
            TRY_CODE,
            lambda c, n: c.post(
                "/api/v1/me/login", json={"email": f"c{n}@example.com", "code": "123456"}
            ),
        ),
        (
            TRY_CODE,
            lambda c, n: c.post(
                f"{BOOKINGS}/BK-2026-00001/access-token",
                json={"email": f"c{n}@example.com", "code": "123456"},
            ),
        ),
        (
            ADMIN_LOGIN,
            lambda c, n: c.post(
                "/api/v1/auth/login", data={"username": f"a{n}@example.com", "password": "wrong"}
            ),
        ),
    ],
    ids=["login code", "booking code", "try login code", "try booking code", "admin login"],
)
def test_too_many_requests_are_refused_for_this_visitor_only(visitor_from, limit, send):
    stranger = visitor_from("203.0.113.7")
    allowed = [send(stranger, number).status_code for number in range(limit.requests)]
    assert 429 not in allowed

    refused = send(stranger, 999)

    assert refused.status_code == 429
    assert "Please try again in" in refused.json()["detail"]
    assert 0 < int(refused.headers["Retry-After"]) <= limit.per.total_seconds()
    assert send(visitor_from("203.0.113.8"), 999).status_code != 429


@pytest.fixture
def form(booking_form):
    """What a customer sends. The email comes from the login."""
    return {name: value for name, value in booking_form.items() if name != "email"}


def test_a_flood_of_bookings_stops_at_the_limit(client, visitor_from, login_as, form, emails):
    """Also with a new account for every booking."""
    script = visitor_from("203.0.113.7")
    answers = [
        script.post(
            MY_BOOKINGS,
            headers=login_as(f"c{number}@example.com"),
            json={
                **form,
                "starts_at": f"{MONDAY if number < 13 else TUESDAY}T{9 + number % 13:02d}:00",
            },
        ).status_code
        for number in range(20)
    ]

    assert answers == [201] * BOOK.requests + [429] * (20 - BOOK.requests)
    assert client.get(f"{ADMIN}/bookings").json()["total"] == BOOK.requests
    assert len(emails()) == BOOK.requests


def test_refused_times_count_too(visitor_from, login_as, form):
    script, login = visitor_from("203.0.113.7"), login_as()
    past = {**form, "starts_at": "2020-01-06T10:00"}

    answers = [
        script.post(MY_BOOKINGS, json=past, headers=login).status_code
        for _ in range(BOOK.requests + 1)
    ]

    assert answers == [409] * BOOK.requests + [429]


def test_typing_mistakes_do_not_count(visitor_from, login_as, form):
    customer, login = visitor_from("203.0.113.7"), login_as()
    for _ in range(BOOK.requests + 5):
        wrong = customer.post(MY_BOOKINGS, json={**form, "mobile_number": "12"}, headers=login)
        assert wrong.status_code == 422

    assert customer.post(MY_BOOKINGS, json=form, headers=login).status_code == 201


def test_both_kinds_of_codes_count_together(visitor_from):
    stranger = visitor_from("203.0.113.7")
    for number in range(SEND_CODE.requests):
        address = LOGIN_CODE if number % 2 else ACCESS_CODE
        assert stranger.post(address, json={"email": f"c{number}@example.com"}).is_success

    for address in (LOGIN_CODE, ACCESS_CODE):
        assert stranger.post(address, json={"email": "x@example.com"}).status_code == 429


def test_staff_can_take_many_bookings_by_phone(client, booking_form):
    """A whole team can share one address, so the admin endpoint has no such limit."""
    for number in range(BOOK.requests + 2):
        form = {
            **booking_form,
            "email": f"c{number}@example.com",
            "starts_at": f"{MONDAY}T{9 + number:02d}:00",
        }
        assert client.post(f"{ADMIN}/bookings", json=form).status_code == 201


def test_after_the_wait_it_works_again_and_old_counts_are_forgotten(db, visitor_from):
    first, second = visitor_from("203.0.113.7"), visitor_from("203.0.113.8")
    for number in range(SEND_CODE.requests + 1):
        last = first.post(LOGIN_CODE, json={"email": f"a{number}@example.com"})
    assert last.status_code == 429
    second.post(LOGIN_CODE, json={"email": "b@example.com"})
    db.execute(update(VisitorRequests).values(resets_at=datetime.now(UTC) - timedelta(seconds=1)))
    db.commit()

    assert first.post(LOGIN_CODE, json={"email": "again@example.com"}).status_code == 202

    [row] = db.scalars(select(VisitorRequests).execution_options(populate_existing=True))
    assert (row.visitor, row.count) == (hash_visitor("203.0.113.7"), 1)


def test_the_address_itself_is_never_stored(db, visitor_from):
    visitor_from("203.0.113.7").post(LOGIN_CODE, json={"email": "a@example.com"})

    assert db.scalar(select(func.count()).select_from(VisitorRequests)) == 1
    assert "203.0.113.7" not in db.scalars(select(VisitorRequests.visitor)).one()


@pytest.mark.parametrize(
    ("one", "other", "same"),
    [
        ("2001:db8:1:2::1", "2001:db8:1:2:ffff::9", True),  # one customer, one /64 network
        ("2001:db8:1:2::1", "2001:db8:1:3::1", False),
        ("::ffff:203.0.113.7", "203.0.113.7", True),
        ("203.0.113.7", "203.0.113.8", False),
    ],
)
def test_who_counts_as_one_visitor(one, other, same):
    assert (hash_visitor(one) == hash_visitor(other)) is same
