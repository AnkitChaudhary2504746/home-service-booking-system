import pytest

from app.modules.admins import cli
from tests.helpers import ADMIN, ADMIN_EMAIL, ADMIN_PASSWORD

LOGIN = "/api/v1/auth/login"
NEW = {"name": "Second Admin", "email": "second@example.com", "password": "another-test-password"}


@pytest.fixture
def second(client, admin):
    response = client.post(f"{ADMIN}/admins", json={**NEW, "role_id": admin.role_id})
    assert response.status_code == 201, response.text
    return response.json()


def login_status(client, email, password):
    return client.post(LOGIN, data={"username": email, "password": password}).status_code


def test_admin_can_add_another_admin(client, second):
    assert "password" not in str(second)
    assert login_status(client, NEW["email"], NEW["password"]) == 200
    assert client.get(f"{ADMIN}/admins").json()["total"] == 2


@pytest.mark.parametrize(
    ("change", "status"),
    [
        ({"email": ADMIN_EMAIL.upper()}, 409),
        ({"password": "too-short"}, 422),
        ({"password": "x" * 129}, 422),
        ({"email": "x"}, 422),
        ({"name": ""}, 422),
        ({"role_id": 999_999}, 404),
    ],
)
def test_invalid_accounts_are_refused(client, admin, change, status):
    response = client.post(f"{ADMIN}/admins", json={**NEW, "role_id": admin.role_id, **change})

    assert response.status_code == status
    assert change.get("password", "never shown") not in response.text


def test_errors_never_repeat_what_was_sent(client):
    incomplete = {"name": "No Email", "role_id": 1, "password": NEW["password"]}

    response = client.post(f"{ADMIN}/admins", json=incomplete)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "email"]
    assert NEW["password"] not in response.text


def test_changing_the_password_ends_older_sessions(client, visitor):
    old = client.post(LOGIN, data={"username": ADMIN_EMAIL, "password": ADMIN_PASSWORD}).json()
    url = f"{ADMIN}/me/password"
    body = {"current_password": "wrong", "new_password": "a-brand-new-password"}
    assert client.post(url, json=body).status_code == 403

    new = client.post(url, json={**body, "current_password": ADMIN_PASSWORD}).json()

    def me(token):
        headers = {"Authorization": f"Bearer {token['access_token']}"}
        return visitor.get(f"{ADMIN}/me", headers=headers).status_code

    assert (me(old), me(new)) == (401, 200)
    assert login_status(client, ADMIN_EMAIL, ADMIN_PASSWORD) == 401
    assert login_status(client, ADMIN_EMAIL, "a-brand-new-password") == 200


def test_admin_can_manage_others_but_not_lock_themselves_out(client, admin, second):
    own, other = f"{ADMIN}/admins/{admin.id}", f"{ADMIN}/admins/{second['id']}"
    assert client.patch(own, json={"is_active": False}).status_code == 409
    assert client.patch(own, json={"password": "a-brand-new-password"}).status_code == 409
    assert client.patch(own, json={"name": "New Name"}).json()["name"] == "New Name"

    assert client.patch(other, json={"password": "reset-by-colleague"}).status_code == 200
    assert login_status(client, NEW["email"], NEW["password"]) == 401
    assert login_status(client, NEW["email"], "reset-by-colleague") == 200
    client.patch(other, json={"is_active": False})
    assert login_status(client, NEW["email"], "reset-by-colleague") == 401
    assert client.patch(f"{ADMIN}/admins/999999", json={"name": "Nobody"}).status_code == 404


@pytest.fixture
def run_cli(db, monkeypatch, capsys):
    class SameSession:
        """Use the test's session, so that everything is undone afterwards."""

        def __enter__(self):
            return db

        def __exit__(self, *_):
            return None

    def _run(answers, passwords):
        answers, passwords = iter(answers), iter(passwords)
        monkeypatch.setattr(cli, "SessionLocal", SameSession)
        monkeypatch.setattr("builtins.input", lambda _: next(answers))
        monkeypatch.setattr(cli, "getpass", lambda _: next(passwords))
        cli.main()
        return capsys.readouterr().out

    return _run


def test_command_creates_the_first_admin(visitor, run_cli):
    output = run_cli(
        ["not-an-email", "first@example.com", "First Admin"],
        ["short", "first-try-password", "different", "first-test-password"] * 1
        + ["first-test-password"],
    )

    assert "created" in output
    assert "first-test-password" not in output
    assert login_status(visitor, "first@example.com", "first-test-password") == 200
    login = {"username": "first@example.com", "password": "first-test-password"}
    token = visitor.post(LOGIN, data=login).json()["access_token"]
    me = visitor.get(f"{ADMIN}/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert me["role"]["full_access"] is True


def test_command_resets_a_password_only_after_a_yes(visitor, admin, run_cli):
    def reset(answer):
        return run_cli([ADMIN_EMAIL, "Ignored", answer], ["reset-test-password"] * 2)

    assert "Nothing changed" in reset("")
    assert login_status(visitor, ADMIN_EMAIL, ADMIN_PASSWORD) == 200
    assert "Password changed" in reset("y")
    assert login_status(visitor, ADMIN_EMAIL, "reset-test-password") == 200
