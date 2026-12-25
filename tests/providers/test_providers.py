import pytest

URL = "/api/v1/admin/providers"
VALID = {
    "name": "Test Provider",
    "email": "provider@example.com",
    "mobile_number": "+91 98765-43210",
}


def names(items):
    return [item["name"] for item in items]


def test_create_provider_cleans_and_saves_details(client, create_service, create_provider):
    service = create_service()

    provider = create_provider(
        name="  Test Provider ",
        email="Provider@Example.com",
        skills=["Pipe fitting", " pipe FITTING ", "Welding"],
        service_ids=[service["id"], service["id"]],
    )

    assert provider["name"] == "Test Provider"
    assert provider["email"] == "provider@example.com"
    assert provider["mobile_number"] == "+919876543210"
    assert provider["skills"] == ["Pipe fitting", "Welding"]
    assert provider["is_active"] is True
    assert names(provider["services"]) == ["Tap repair"]
    assert client.get(f"{URL}/{provider['id']}").json() == provider


def test_categories_come_from_the_services_offered(
    client, create_category, create_service, create_provider
):
    plumbing, cleaning = create_category("Plumbing"), create_category("Cleaning")
    tap = create_service(name="Tap repair", category_id=plumbing["id"])
    pipe = create_service(name="Pipe repair", category_id=plumbing["id"])
    deep = create_service(name="Deep cleaning", category_id=cleaning["id"])

    provider = create_provider(service_ids=[tap["id"], pipe["id"], deep["id"]])
    assert names(provider["categories"]) == ["Cleaning", "Plumbing"]

    updated = client.patch(f"{URL}/{provider['id']}", json={"service_ids": [tap["id"]]}).json()
    assert names(updated["services"]) == ["Tap repair"]
    assert names(updated["categories"]) == ["Plumbing"]


@pytest.mark.parametrize(
    "change",
    [
        {"name": " "},
        {"email": "not-an-email"},
        {"mobile_number": "12345"},
        {"mobile_number": "call me maybe"},
        {"mobile_number": "+1234567890123456"},
        {"skills": [""]},
        {"skills": ["x" * 51]},
        {"service_ids": [0]},
        {"unknown_field": "typo"},
    ],
)
def test_create_rejects_invalid_data(client, change):
    assert client.post(URL, json={**VALID, **change}).status_code == 422


@pytest.mark.parametrize("field", ["name", "email", "mobile_number"])
def test_create_requires_contact_details(client, field):
    body = {key: value for key, value in VALID.items() if key != field}

    assert client.post(URL, json=body).status_code == 422


def test_duplicate_email_is_rejected_ignoring_case(client, create_provider):
    create_provider(email="first@example.com")
    other = create_provider(email="second@example.com")

    created = client.post(URL, json={**VALID, "email": "FIRST@example.com"})
    updated = client.patch(f"{URL}/{other['id']}", json={"email": "First@example.com"})

    assert created.status_code == updated.status_code == 409
    assert created.json() == {"detail": "A provider with this email already exists"}
    assert client.get(URL).json()["total"] == 2


def test_unknown_services_are_named_and_nothing_is_saved(client, create_service, create_provider):
    service = create_service()
    provider = create_provider(service_ids=[service["id"]])

    created = client.post(
        URL,
        json={**VALID, "email": "new@example.com", "service_ids": [service["id"], 888888, 999999]},
    )
    updated = client.patch(
        f"{URL}/{provider['id']}", json={"name": "Changed", "service_ids": [999999]}
    )

    assert created.status_code == updated.status_code == 404
    assert created.json() == {"detail": "Service not found: 888888, 999999"}
    assert client.get(URL).json()["total"] == 1


def test_update_changes_only_the_fields_sent(client, create_service, create_provider):
    service = create_service()
    provider = create_provider(skills=["Welding"], service_ids=[service["id"]])

    body = client.patch(f"{URL}/{provider['id']}", json={"name": "New Name"}).json()

    assert body == {**provider, "name": "New Name", "updated_at": body["updated_at"]}


def test_services_and_skills_can_be_cleared(client, create_service, create_provider):
    provider = create_provider(skills=["Welding"], service_ids=[create_service()["id"]])

    body = client.patch(f"{URL}/{provider['id']}", json={"skills": [], "service_ids": []}).json()

    assert body["skills"] == body["services"] == body["categories"] == []


@pytest.mark.parametrize("field", ["name", "email", "skills", "service_ids", "is_active"])
def test_update_rejects_null(client, create_provider, field):
    provider = create_provider()

    assert client.patch(f"{URL}/{provider['id']}", json={field: None}).status_code == 422


def test_unknown_provider_returns_404(client):
    assert client.get(f"{URL}/999999").status_code == 404
    assert client.patch(f"{URL}/999999", json={"name": "Someone"}).status_code == 404


def test_list_filters_and_paginates(client, create_category, create_service, create_provider):
    cleaning = create_category("Cleaning")
    tap = create_service(name="Tap repair")
    deep = create_service(name="Deep cleaning", category_id=cleaning["id"])
    create_provider(name="Alpha", email="a@example.com", service_ids=[tap["id"], deep["id"]])
    create_provider(name="Beta", email="b@example.com", service_ids=[tap["id"]])
    create_provider(name="Gamma", email="c@example.com", service_ids=[], is_active=False)

    def listed(**params):
        return names(client.get(URL, params=params).json()["items"])

    assert listed() == ["Alpha", "Beta", "Gamma"]
    assert listed(service_id=tap["id"]) == ["Alpha", "Beta"]
    assert listed(category_id=cleaning["id"]) == ["Alpha"]
    assert listed(is_active=False) == ["Gamma"]
    assert listed(search="BET") == ["Beta"]
    assert listed(limit=1, offset=1) == ["Beta"]
    assert client.get(URL, params={"limit": 1}).json()["total"] == 3


def test_provider_can_be_deactivated_and_reactivated(client, create_provider):
    url = f"{URL}/{create_provider()['id']}"

    assert client.patch(url, json={"is_active": False}).json()["is_active"] is False
    assert client.patch(url, json={"is_active": True}).json()["is_active"] is True
