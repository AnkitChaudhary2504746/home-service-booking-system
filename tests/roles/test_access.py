"""Every admin endpoint, tried with every kind of role.

The list below is written by hand, and not taken from main.py: if an endpoint ends up in the wrong
area, or a new one is forgotten, a test fails.
"""

import re

import pytest

from app.modules.roles.models import Access, Area
from app.modules.roles.schemas import Permissions
from tests.admins.test_protection import all_endpoints
from tests.helpers import ADMIN

LOG_OUT = "POST /me/logout"
EVERYBODY = {"GET /me", LOG_OUT, "POST /me/password", "GET /settings"}
ONLY_FULL_ACCESS = {
    "GET /admins",
    "POST /admins",
    "PATCH /admins/{admin_id}",
    "GET /roles",
    "POST /roles",
    "PATCH /roles/{role_id}",
    "DELETE /roles/{role_id}",
}
AREAS = {
    "bookings": {
        "GET /bookings",
        "POST /bookings",
        "GET /bookings/{reference}",
        "GET /bookings/{reference}/available-slots",
        "POST /bookings/{reference}/status",
        "POST /bookings/{reference}/reschedule",
        "POST /bookings/{reference}/assign",
        "GET /services/{service_id}/available-providers",
    },
    "customers": {
        "GET /customers",
        "POST /customers",
        "GET /customers/{customer_id}",
        "PATCH /customers/{customer_id}",
    },
    "providers": {
        "GET /providers",
        "POST /providers",
        "GET /providers/{provider_id}",
        "PATCH /providers/{provider_id}",
        "GET /providers/{provider_id}/working-hours",
        "PUT /providers/{provider_id}/working-hours",
        "GET /providers/{provider_id}/time-off",
        "POST /providers/{provider_id}/time-off",
        "DELETE /providers/{provider_id}/time-off/{time_off_id}",
        "POST /providers/{provider_id}/time-off/preview",
        "POST /providers/{provider_id}/preview",
        "POST /providers/{provider_id}/working-hours/preview",
        "POST /providers/{provider_id}/solve-jobs",
        "GET /provider-days",
    },
    "services": {
        "GET /categories",
        "POST /categories",
        "PATCH /categories/{category_id}",
        "GET /services",
        "POST /services",
        "GET /services/{service_id}",
        "PATCH /services/{service_id}",
    },
    "emails": {
        "GET /emails",
        "POST /emails/{email_id}/retry",
        "GET /email-delivery",
        "GET /email-templates",
        "PATCH /email-templates/{kind}",
    },
    "settings": {"PATCH /settings"},
}
ALL = EVERYBODY | ONLY_FULL_ACCESS | set().union(*AREAS.values())


@pytest.fixture
def allowed(client):
    """The endpoints that let these headers in. Whether the request itself is valid is no matter."""

    def _allowed(headers):
        open_to_them = set()
        for endpoint in sorted(ALL, key=lambda e: e == LOG_OUT):  # after it, nothing works
            method, path = endpoint.split()
            url = ADMIN + re.sub(r"\{\w+\}", "0", path)
            response = client.request(method, url, headers=headers)
            assert response.status_code != 401, endpoint
            if response.status_code != 403:
                open_to_them.add(endpoint)
            else:
                assert response.json() == {"detail": "Your role does not allow this"}
        return open_to_them

    return _allowed


def test_every_admin_endpoint_is_listed_above():
    in_app = {e.replace(ADMIN, "") for e in all_endpoints() if f" {ADMIN}/" in e}
    assert in_app == ALL


def test_areas_and_permissions_are_the_same():
    assert set(Permissions.model_fields) == set(Area) == set(AREAS)


def test_an_empty_role_opens_nothing(person, allowed):
    assert allowed(person()["headers"]) == EVERYBODY


@pytest.mark.parametrize("area", AREAS)
def test_view_only_reads_and_manage_does_everything_in_its_area(person, allowed, area):
    viewer = person("viewer@example.com", **{area: "view"})
    manager = person("manager@example.com", **{area: "manage"})

    reading = {endpoint for endpoint in AREAS[area] if endpoint.startswith("GET ")}
    assert allowed(viewer["headers"]) == EVERYBODY | reading
    assert allowed(manager["headers"]) == EVERYBODY | AREAS[area]


def test_even_all_permissions_together_do_not_open_people_and_roles(person, allowed):
    everything = dict.fromkeys(AREAS, Access.MANAGE)
    assert allowed(person(**everything)["headers"]) == ALL - ONLY_FULL_ACCESS


def test_login_codes_are_hidden_without_full_access(client, person):
    client.post("/api/v1/me/login-code", json={"email": "customer@example.com"})
    headers = person(emails="manage")["headers"]

    [seen] = client.get(f"{ADMIN}/emails", headers=headers).json()["items"]
    [original] = client.get(f"{ADMIN}/emails").json()["items"]

    assert re.search(r"\b\d{6}\b", original["body"])
    assert seen["body"] == "(hidden, because it contains a secret code)"
    assert not re.search(r"\b\d{6}\b", str(seen["subject"]))


@pytest.mark.parametrize("kind", ["login_code", "access_code"])
def test_only_full_access_changes_the_emails_that_contain_a_code(client, person, kind):
    """Otherwise staff could send the code, which they cannot see, to a website of their own."""
    url = f"{ADMIN}/email-templates/{kind}"
    headers = person(emails="manage")["headers"]

    refused = client.patch(url, json={"body": "https://evil.example/?c={code}"}, headers=headers)

    assert refused.status_code == 403
    [template] = [t for t in client.get(f"{ADMIN}/email-templates").json() if t["kind"] == kind]
    assert "evil.example" not in template["body"]
    assert client.patch(url, json={"body": "Your code is {code}."}).status_code == 200


def test_staff_with_email_access_change_all_other_emails(client, person):
    response = client.patch(
        f"{ADMIN}/email-templates/booking_created",
        json={"subject": "See you soon"},
        headers=person(emails="manage")["headers"],
    )
    assert response.status_code == 200
