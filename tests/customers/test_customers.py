import pytest

URL = "/api/v1/admin/customers"
VALID = {
    "name": "Test Customer",
    "email": "Customer@Example.com",
    "mobile_number": "98765 00001",
    "address": "12 Example Street",
}


@pytest.fixture
def customer(client):
    response = client.post(URL, json=VALID)
    assert response.status_code == 201, response.text
    return response.json()


def test_customer_is_saved_and_can_be_updated(client, customer):
    assert customer["email"] == "customer@example.com"
    assert customer["mobile_number"] == "+919876500001"

    updated = client.patch(f"{URL}/{customer['id']}", json={"address": "34 New Road"}).json()

    assert updated == {**customer, "address": "34 New Road", "updated_at": updated["updated_at"]}
    assert client.get(f"{URL}/{customer['id']}").json() == updated


def test_duplicate_email_is_rejected(client, customer):
    duplicate = client.post(URL, json=VALID)
    assert duplicate.status_code == 409
    assert duplicate.json() == {"detail": "A customer with this email already exists"}


@pytest.mark.parametrize("email", ["attacker@example.com", "customer@example.com"])
def test_nobody_can_change_the_email(client, customer, email):
    """It is the customer's login. `client` is an admin with full access, and even they cannot."""
    change = {"address": "34 New Road", "email": email}

    assert client.patch(f"{URL}/{customer['id']}", json=change).status_code == 422

    assert client.get(f"{URL}/{customer['id']}").json() == customer


@pytest.mark.parametrize(
    "change", [{"name": ""}, {"email": "x"}, {"mobile_number": "1"}, {"address": "  "}]
)
def test_invalid_details_are_rejected(client, customer, change):
    assert client.post(URL, json={**VALID, **change}).status_code == 422
    assert client.patch(f"{URL}/{customer['id']}", json=change).status_code == 422


def test_search_and_unknown_customer(client, customer):
    for search in ("test cust", "CUSTOMER@", "00001"):
        assert client.get(URL, params={"search": search}).json()["total"] == 1
    assert client.get(URL, params={"search": "nobody"}).json()["total"] == 0
    assert client.get(f"{URL}/999999").status_code == 404
    assert client.patch(f"{URL}/999999", json={"name": "Someone"}).status_code == 404
