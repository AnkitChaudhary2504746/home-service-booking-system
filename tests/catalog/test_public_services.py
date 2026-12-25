URL = "/api/v1/services"
ADMIN_URL = "/api/v1/admin/services"


def test_customers_see_only_active_services(client, create_service):
    active = create_service(name="Tap repair")
    inactive = create_service(name="Old service", is_active=False)

    body = client.get(URL).json()

    assert [s["id"] for s in body["items"]] == [active["id"]]
    assert body["total"] == 1
    assert client.get(f"{URL}/{active['id']}").status_code == 200
    assert client.get(f"{URL}/{inactive['id']}").status_code == 404


def test_deactivating_hides_and_reactivating_shows_a_service(client, create_service):
    service = create_service()

    client.patch(f"{ADMIN_URL}/{service['id']}", json={"is_active": False})
    assert client.get(f"{URL}/{service['id']}").status_code == 404

    client.patch(f"{ADMIN_URL}/{service['id']}", json={"is_active": True})
    assert client.get(f"{URL}/{service['id']}").status_code == 200


def test_customers_do_not_see_admin_fields(client, create_service):
    service = create_service()

    body = client.get(f"{URL}/{service['id']}").json()

    assert set(body) == {"id", "name", "description", "category", "price", "duration_minutes"}


def test_customers_can_filter_by_category(client, create_category, create_service):
    cleaning = create_category("Cleaning")
    create_service(name="Tap repair")
    create_service(name="Deep cleaning", category_id=cleaning["id"])

    body = client.get(URL, params={"category_id": cleaning["id"]}).json()

    assert [s["name"] for s in body["items"]] == ["Deep cleaning"]
