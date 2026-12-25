import pytest

URL = "/api/v1/admin/services"


def test_create_service_returns_saved_service_with_defaults(client, service_payload):
    response = client.post(URL, json={**service_payload, "name": "  Tap repair  "})

    assert response.status_code == 201
    body = response.json()
    assert body["id"] > 0
    assert body["name"] == "Tap repair"
    assert body["price"] == "499.00"
    assert body["duration_minutes"] == 60
    assert body["is_active"] is True
    assert client.get(f"{URL}/{body['id']}").json() == body


@pytest.mark.parametrize(
    "change",
    [
        {"name": "   "},
        {"name": "x" * 101},
        {"description": ""},
        {"category_id": "plumbing"},
        {"category_id": 0},
        {"price": "0"},
        {"price": "-5"},
        {"price": "10.999"},
        {"price": "NaN"},
        {"duration_minutes": 0},
        {"duration_minutes": 1441},
        {"unknown_field": "typo"},
    ],
)
def test_create_service_rejects_invalid_data(client, service_payload, change):
    assert client.post(URL, json={**service_payload, **change}).status_code == 422


def test_create_service_rejects_duplicate_name_ignoring_case(
    client, service_payload, create_service
):
    create_service(name="Tap repair")

    response = client.post(URL, json={**service_payload, "name": "TAP REPAIR"})

    assert response.status_code == 409
    assert response.json() == {"detail": "A service with this name already exists"}
    assert client.get(URL).json()["total"] == 1


def test_update_changes_only_the_fields_sent(client, create_service):
    service = create_service()

    response = client.patch(f"{URL}/{service['id']}", json={"price": "550.50"})

    assert response.status_code == 200
    body = response.json()
    assert body["price"] == "550.50"
    assert body["name"] == service["name"]
    assert body["description"] == service["description"]


def test_update_rejects_name_used_by_another_service(client, create_service):
    create_service(name="Tap repair")
    other = create_service(name="Pipe repair")

    response = client.patch(f"{URL}/{other['id']}", json={"name": "tap repair"})

    assert response.status_code == 409
    assert client.get(f"{URL}/{other['id']}").json()["name"] == "Pipe repair"


@pytest.mark.parametrize("change", [{"name": None}, {"price": None}, {"price": "0"}])
def test_update_rejects_null_and_invalid_values(client, create_service, change):
    service = create_service()

    assert client.patch(f"{URL}/{service['id']}", json=change).status_code == 422


def test_service_must_use_an_existing_category(client, service_payload, create_service):
    service = create_service()

    created = client.post(URL, json={**service_payload, "name": "Other", "category_id": 999999})
    updated = client.patch(f"{URL}/{service['id']}", json={"category_id": 999999})

    assert created.status_code == updated.status_code == 404
    assert created.json() == {"detail": "Category not found"}


def test_service_can_move_to_another_category(client, create_category, create_service):
    service = create_service()
    other = create_category("Electrical")

    body = client.patch(f"{URL}/{service['id']}", json={"category_id": other["id"]}).json()

    assert body["category"] == {"id": other["id"], "name": "Electrical"}


def test_unknown_service_returns_404(client):
    assert client.get(f"{URL}/999999").status_code == 404
    assert client.patch(f"{URL}/999999", json={"price": "10"}).status_code == 404


def test_id_outside_database_range_is_rejected(client):
    assert client.get(f"{URL}/99999999999").status_code == 422


def test_list_filters_and_paginates(client, create_category, create_service):
    cleaning = create_category("Cleaning")["id"]
    create_service(name="Tap repair")
    create_service(name="Deep cleaning", category_id=cleaning)
    create_service(name="Sofa cleaning", category_id=cleaning, is_active=False)

    def names(**params):
        return [s["name"] for s in client.get(URL, params=params).json()["items"]]

    assert names() == ["Deep cleaning", "Sofa cleaning", "Tap repair"]
    assert names(category_id=cleaning) == ["Deep cleaning", "Sofa cleaning"]
    assert names(is_active=False) == ["Sofa cleaning"]
    assert names(search="TAP") == ["Tap repair"]
    assert names(search="%") == []

    page = client.get(URL, params={"limit": 1, "offset": 1}).json()
    assert [s["name"] for s in page["items"]] == ["Sofa cleaning"]
    assert page["total"] == 3
