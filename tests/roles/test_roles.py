"""Creating, changing and giving out roles."""

import pytest

from app.core.exceptions import ForbiddenError
from app.modules.admins.schemas import AdminUpdate
from app.modules.admins.service import AdminService
from tests.helpers import ADMIN

ROLES = f"{ADMIN}/roles"
NOTHING = dict.fromkeys(
    ("bookings", "customers", "providers", "services", "emails", "settings"), "none"
)


def test_there_are_two_roles_at_the_start(client):
    admin, hr = client.get(ROLES).json()
    assert (admin["name"], admin["full_access"]) == ("Admin", True)
    assert (hr["name"], hr["full_access"]) == ("HR", False)
    assert hr["permissions"]["bookings"] == "manage"
    assert hr["permissions"]["settings"] == "none"


def test_create_change_and_delete_a_role(client, create_role):
    role = create_role(bookings="view")
    assert role["permissions"] == {**NOTHING, "bookings": "view"}

    url = f"{ROLES}/{role['id']}"
    renamed = client.patch(url, json={"name": "Front desk"}).json()
    assert renamed["permissions"] == role["permissions"]
    changed = client.patch(url, json={"permissions": {"emails": "manage"}}).json()
    assert changed["name"] == "Front desk"
    assert changed["permissions"] == {**NOTHING, "emails": "manage"}

    assert client.delete(url).status_code == 204
    assert client.delete(url).status_code == 404


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"name": "hr", "permissions": {}}, 409),
        ({"name": " ", "permissions": {}}, 422),
        ({"name": "Boss", "permissions": {"bookings": "everything"}}, 422),
        ({"name": "Boss", "permissions": {"admins": "manage"}}, 422),
        ({"name": "Boss", "permissions": {}, "full_access": True}, 422),
        ({"name": "Boss"}, 422),
    ],
)
def test_wrong_roles_are_refused(client, body, status):
    assert client.post(ROLES, json=body).status_code == status


def test_full_access_cannot_be_changed_or_deleted(client, admin):
    url = f"{ROLES}/{admin.role_id}"
    assert client.patch(url, json={"permissions": {}}).status_code == 409
    assert client.delete(url).status_code == 409


def test_a_role_in_use_cannot_be_deleted(client, person):
    somebody = person(bookings="view")
    response = client.delete(f"{ROLES}/{somebody['role']['id']}")
    assert response.status_code == 409
    assert "Give them another one first" in response.json()["detail"]


def test_a_changed_role_counts_at_once(client, person):
    somebody = person(bookings="view")
    see = lambda: client.get(f"{ADMIN}/bookings", headers=somebody["headers"]).status_code  # noqa: E731
    assert see() == 200

    client.patch(f"{ROLES}/{somebody['role']['id']}", json={"permissions": {}})
    assert see() == 403


def test_a_new_role_counts_at_once(client, person, admin):
    somebody = person()
    url = f"{ADMIN}/admins/{somebody['id']}"
    assert client.get(ROLES, headers=somebody["headers"]).status_code == 403

    assert client.patch(url, json={"role_id": admin.role_id}).json()["role"]["name"] == "Admin"
    assert client.get(ROLES, headers=somebody["headers"]).status_code == 200
    assert client.patch(url, json={"role_id": 999_999}).status_code == 404


def test_nobody_changes_their_own_role(client, admin, create_role):
    url = f"{ADMIN}/admins/{admin.id}"
    assert client.patch(url, json={"role_id": create_role()["id"]}).status_code == 409
    # Sending the role they already have is fine: the form always sends it.
    assert client.patch(url, json={"role_id": admin.role_id, "name": "Me"}).status_code == 200


def test_two_admins_cannot_remove_each_other(db, admin, create_role, person):
    """The first change is saved while the second one, sent at the same moment, still waits."""
    other = person("other@example.com", role={"id": admin.role_id})
    small = create_role()
    accounts = AdminService(db)
    accounts.update_admin(admin.id, AdminUpdate(role_id=small["id"]), changed_by=other["id"])

    with pytest.raises(ForbiddenError):
        accounts.update_admin(other["id"], AdminUpdate(role_id=small["id"]), changed_by=admin.id)
    with pytest.raises(ForbiddenError):
        accounts.update_admin(other["id"], AdminUpdate(is_active=False), changed_by=admin.id)


def test_me_tells_what_the_role_allows(client, person):
    me = client.get(f"{ADMIN}/me", headers=person(services="view")["headers"]).json()
    assert me["role"]["full_access"] is False
    assert me["role"]["permissions"] == {**NOTHING, "services": "view"}
