"""PostgreSQL cannot store the character number 0. That is a wrong request, not a crash."""

import pytest

from tests.helpers import ADMIN

BAD = "abc\x00def"


@pytest.mark.parametrize("field", ["name", "address", "issue_description"])
def test_booking_form(client, db, booking_form, provider, set_hours, field):
    set_hours(provider, {"weekday": "monday", "start_time": "09:00", "end_time": "18:00"})
    response = client.post(f"{ADMIN}/bookings", json={**booking_form, field: BAD})
    assert response.status_code == 422
    assert "cannot be saved" in response.json()["detail"]
    # The next request works as always. On the server, it has a database session of its own.
    db.rollback()
    assert client.post(f"{ADMIN}/bookings", json=booking_form).status_code == 201


@pytest.mark.parametrize(
    ("method", "path", "request_"),
    [
        ("GET", "/customers", {"params": {"search": BAD}}),
        ("GET", "/bookings", {"params": {"search": BAD}}),
        ("GET", "/emails", {"params": {"recipient": BAD}}),
        ("POST", "/categories", {"json": {"name": BAD}}),
        ("POST", "/roles", {"json": {"name": BAD, "permissions": {}}}),
        ("PATCH", "/settings", {"json": {"booking_headline": BAD}}),
    ],
)
def test_admin(client, method, path, request_):
    assert client.request(method, f"{ADMIN}{path}", **request_).status_code == 422
