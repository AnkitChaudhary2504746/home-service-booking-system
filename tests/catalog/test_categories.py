import pytest

ADMIN = "/api/v1/admin/categories"
PUBLIC = "/api/v1/categories"
PUBLIC_SERVICES = "/api/v1/services"


def test_admin_can_add_any_new_category(client, create_category, create_service):
    painting = create_category("Painting")

    service = create_service(name="Wall painting", category_id=painting["id"])

    assert service["category"] == {"id": painting["id"], "name": "Painting"}


def test_renaming_a_category_updates_its_services(client, create_category, create_service):
    category = create_category("AC")
    service = create_service(category_id=category["id"])

    response = client.patch(f"{ADMIN}/{category['id']}", json={"name": "AC service"})

    assert response.status_code == 200
    shown = client.get(f"{PUBLIC_SERVICES}/{service['id']}").json()
    assert shown["category"]["name"] == "AC service"


def test_duplicate_category_name_is_rejected_ignoring_case(client, create_category):
    create_category("Plumbing")
    other = create_category("Cleaning")

    created = client.post(ADMIN, json={"name": "PLUMBING"})
    renamed = client.patch(f"{ADMIN}/{other['id']}", json={"name": "plumbing"})

    assert created.status_code == renamed.status_code == 409
    assert created.json() == {"detail": "A category with this name already exists"}


@pytest.mark.parametrize("body", [{}, {"name": " "}, {"name": "x" * 51}, {"name": None}])
def test_invalid_category_is_rejected(client, body):
    assert client.post(ADMIN, json=body).status_code == 422


def test_null_update_and_unknown_category_are_rejected(client, create_category):
    category = create_category()

    assert client.patch(f"{ADMIN}/{category['id']}", json={"name": None}).status_code == 422
    assert client.patch(f"{ADMIN}/999999", json={"name": "Other"}).status_code == 404


def test_deactivating_a_category_hides_it_and_its_services(client, create_category, create_service):
    hidden = create_category("Cleaning")
    visible = create_category("Plumbing")
    hidden_service = create_service(name="Deep cleaning", category_id=hidden["id"])
    visible_service = create_service(name="Tap repair", category_id=visible["id"])

    client.patch(f"{ADMIN}/{hidden['id']}", json={"is_active": False})

    category_ids = [c["id"] for c in client.get(PUBLIC).json()["items"]]
    assert visible["id"] in category_ids
    assert hidden["id"] not in category_ids
    services = client.get(PUBLIC_SERVICES).json()
    assert [s["id"] for s in services["items"]] == [visible_service["id"]]
    assert services["total"] == 1
    assert client.get(f"{PUBLIC_SERVICES}/{hidden_service['id']}").status_code == 404
    # Admins still see it, and can turn it back on.
    assert client.get(ADMIN, params={"is_active": False}).json()["total"] == 1
    client.patch(f"{ADMIN}/{hidden['id']}", json={"is_active": True})
    assert client.get(f"{PUBLIC_SERVICES}/{hidden_service['id']}").status_code == 200
