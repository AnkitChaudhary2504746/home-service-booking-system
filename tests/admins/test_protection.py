"""The safety net: no admin endpoint may ever work without a login."""

import re

from app.main import app
from tests.helpers import ADMIN

# Every endpoint that is open on purpose. A new public endpoint must be added here by hand.
OPEN_TO_EVERYONE = {
    "GET /health",
    "POST /api/v1/auth/login",
    "GET /api/v1/business",
    "GET /api/v1/categories",
    "GET /api/v1/services",
    "GET /api/v1/services/{service_id}",
    "GET /api/v1/services/{service_id}/available-slots",
    "GET /api/v1/services/{service_id}/available-days",
    # These check the booking's own code or token instead.
    "POST /api/v1/bookings/{reference}/access-code",
    "POST /api/v1/bookings/{reference}/access-token",
    "GET /api/v1/bookings/{reference}",
    "GET /api/v1/bookings/{reference}/available-slots",
    "POST /api/v1/bookings/{reference}/reschedule",
    "POST /api/v1/bookings/{reference}/cancel",
    # Customer login. Everything after it checks the customer's own token.
    "POST /api/v1/me/login-code",
    "POST /api/v1/me/login",
    "POST /api/v1/me/logout",
    "GET /api/v1/me",
    "PUT /api/v1/me/profile",
    "GET /api/v1/me/bookings",
    "POST /api/v1/me/bookings",
    "GET /api/v1/me/bookings/{reference}",
    "GET /api/v1/me/bookings/{reference}/available-slots",
    "GET /api/v1/me/bookings/{reference}/available-days",
    "POST /api/v1/me/bookings/{reference}/reschedule",
    "POST /api/v1/me/bookings/{reference}/cancel",
}


def all_endpoints() -> set[str]:
    return {
        f"{method.upper()} {path}"
        for path, methods in app.openapi()["paths"].items()
        for method in methods
    }


def test_only_the_expected_endpoints_are_public():
    admin_endpoints = {e for e in all_endpoints() if f" {ADMIN}/" in e}

    assert all_endpoints() - admin_endpoints == OPEN_TO_EVERYONE
    assert len(admin_endpoints) > 30


def test_every_admin_endpoint_refuses_visitors(visitor):
    for endpoint in sorted(all_endpoints() - OPEN_TO_EVERYONE):
        method, path = endpoint.split()
        path = re.sub(r"\{(\w+)\}", "1", path)

        for headers in ({}, {"Authorization": "Bearer wrong"}):
            response = visitor.request(method, path, headers=headers)
            assert response.status_code == 401, f"{endpoint}: {response.status_code}"
            assert response.json() == {"detail": "Please log in"}
            assert response.headers["WWW-Authenticate"] == "Bearer"
