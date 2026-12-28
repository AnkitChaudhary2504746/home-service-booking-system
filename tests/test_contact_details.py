"""Names, email addresses and mobile numbers have the same rules wherever they are saved."""

import pytest

from tests.helpers import ADMIN, MONDAY, period

PERSON = {
    "name": "Asha Patel",
    "email": "asha@example.com",
    "mobile_number": "98765 00001",
    "address": "12 Example Street",
}


@pytest.fixture(params=["customer", "provider", "booking", "account"])
def save(request, client, login_as, provider, service, set_hours):
    """Send a person to one of the four places where they are saved."""
    set_hours(provider, period("monday", "09:00", "18:00"))
    visit = {
        "service_id": service["id"],
        "issue_description": "The tap is leaking.",
        "starts_at": f"{MONDAY}T10:00",
    }

    def _save(**changes):
        person = {**PERSON, **changes}
        if request.param == "customer":
            return client.post(f"{ADMIN}/customers", json=person)
        if request.param == "booking":
            return client.post(f"{ADMIN}/bookings", json={**person, **visit})
        if request.param == "provider":
            del person["address"]
            return client.post(f"{ADMIN}/providers", json=person)
        del person["email"]
        return client.put("/api/v1/me/profile", json=person, headers=login_as())

    return _save


def number_in(response):
    body = response.json()
    person = body.get("profile") or body
    return person.get("mobile_number") or person["contact_mobile_number"]


@pytest.mark.parametrize(
    "typed", ["98765 00001", "+91 98765-00001", "919876500001", "09876500001", "+919876500001"]
)
def test_every_way_to_write_a_number_is_saved_the_same(save, typed):
    response = save(mobile_number=typed)
    assert response.is_success, response.text
    assert number_in(response) == "+919876500001"


@pytest.mark.parametrize(
    "typed", ["", "98765", "987650000", "98765000011", "98765abcde", "+1 98765 00001", "+91"]
)
def test_a_wrong_number_is_refused_at_its_field(save, typed):
    response = save(mobile_number=typed)
    assert response.status_code == 422
    assert [problem["loc"] for problem in response.json()["detail"]] == [["body", "mobile_number"]]


@pytest.mark.parametrize("name", ["Asha Patel", "अंकित चौधरी", "Renée O'Neil-Smith Jr.", "李 小龙"])
def test_names_of_every_language(save, name):
    assert save(name=name).is_success


@pytest.mark.parametrize("name", ["Asha 2", "<b>Asha</b>", "asha@home", "A", "..", "Asha\nPatel"])
def test_a_wrong_name_is_refused(save, name):
    response = save(name=name)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "name"]


def test_another_country_has_other_numbers(client):
    rules = {"country_code": "+971", "mobile_digits": 9}
    assert client.patch(f"{ADMIN}/settings", json=rules).status_code == 200

    saved = client.post(f"{ADMIN}/customers", json={**PERSON, "mobile_number": "50 123 4567"})
    assert saved.json()["mobile_number"] == "+971501234567"

    refused = client.post(f"{ADMIN}/customers", json={**PERSON, "email": "b@example.com"})
    assert refused.json()["detail"][0]["msg"] == "must be +971 and 9 digits"


@pytest.mark.parametrize("email", ["asha", "asha@", "asha@example", "@example.com", "a b@c.de"])
def test_a_wrong_email_is_refused(client, email):
    response = client.post(f"{ADMIN}/customers", json={**PERSON, "email": email})
    assert response.status_code == 422
