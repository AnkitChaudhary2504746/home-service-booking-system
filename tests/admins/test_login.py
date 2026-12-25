from datetime import UTC, datetime, timedelta

import jwt
import pytest
from pydantic import ValidationError
from sqlalchemy import select, update

from app.core.config import Settings, get_settings
from app.modules.admins.models import Admin, EndedLogin
from app.modules.admins.security import TokenData, create_token
from tests.helpers import ADMIN, ADMIN_EMAIL, ADMIN_PASSWORD

LOGIN = "/api/v1/auth/login"


@pytest.fixture
def log_in(visitor, admin):
    def _log_in(email=ADMIN_EMAIL, password=ADMIN_PASSWORD, expected=200):
        response = visitor.post(LOGIN, data={"username": email, "password": password})
        assert response.status_code == expected, response.text
        return response.json()

    return _log_in


@pytest.fixture
def me(visitor):
    """The status code of GET /admin/me with this token."""

    def _me(token):
        headers = {"Authorization": f"Bearer {token}"}
        return visitor.get(f"{ADMIN}/me", headers=headers).status_code

    return _me


def test_login_opens_the_admin_endpoints(visitor, log_in):
    token = log_in(email="ADMIN@example.com")["access_token"]

    response = visitor.get(f"{ADMIN}/me", headers={"Authorization": f"Bearer {token}"})

    assert response.json()["email"] == ADMIN_EMAIL
    assert "password" not in response.text


def test_every_failed_login_looks_the_same(db, admin, log_in):
    wrong_password = log_in(password="wrong", expected=401)

    assert log_in(email="nobody@example.com", expected=401) == wrong_password
    assert log_in(email="not an email", expected=401) == wrong_password
    assert log_in(email="a\x00b@example.com", expected=401) == wrong_password
    assert log_in(password=ADMIN_PASSWORD + "x" * 5000, expected=401) == wrong_password
    admin.is_active = False
    db.commit()
    assert log_in(expected=401) == wrong_password


def test_login_pauses_after_five_wrong_passwords(db, log_in):
    for _ in range(5):
        log_in(password="wrong", expected=401)
    log_in(expected=401)  # even the right password has to wait

    db.execute(update(Admin).values(login_paused_until=datetime.now(UTC) - timedelta(seconds=1)))
    db.commit()
    log_in()


def test_a_correct_login_resets_the_count(log_in):
    for _ in range(2):
        for _ in range(4):
            log_in(password="wrong", expected=401)
        log_in()


def test_forged_and_expired_tokens_are_refused(admin, me):
    in_an_hour = datetime.now(UTC) + timedelta(hours=1)
    data = TokenData(admin_id=admin.id, token_version=admin.token_version)
    claims = {"sub": str(admin.id), "ver": 1, "jti": "test", "exp": in_an_hour}
    key = get_settings().secret_key.get_secret_value()

    assert me(create_token(data, in_an_hour)) == 200
    assert me(create_token(data, datetime.now(UTC) - timedelta(seconds=1))) == 401
    assert me(jwt.encode(claims, "another key that is long enough!!", algorithm="HS256")) == 401
    assert me(jwt.encode(claims, None, algorithm="none")) == 401
    assert me(jwt.encode({"sub": str(admin.id), "ver": 1}, key, algorithm="HS256")) == 401
    assert me(jwt.encode({**claims, "sub": "x"}, key, algorithm="HS256")) == 401
    assert me(create_token(TokenData(999999, 1), in_an_hour)) == 401


def test_deactivated_admin_loses_access_at_once(db, admin, log_in, me):
    token = log_in()["access_token"]

    admin.is_active = False
    db.commit()

    assert me(token) == 401


@pytest.mark.parametrize("key", [None, "", "too short"])
def test_app_does_not_start_without_a_proper_secret_key(monkeypatch, key):
    monkeypatch.delenv("SECRET_KEY")
    values = {} if key is None else {"secret_key": key}

    with pytest.raises(ValidationError, match="secret_key"):
        Settings(_env_file=None, database_url="unused", **values)


def test_logging_out_ends_only_this_login(visitor, log_in, me):
    laptop, phone = log_in()["access_token"], log_in()["access_token"]
    log_out = lambda: visitor.post(  # noqa: E731
        f"{ADMIN}/me/logout", headers={"Authorization": f"Bearer {laptop}"}
    )
    assert (me(laptop), me(phone)) == (200, 200)

    assert log_out().status_code == 204

    assert (me(laptop), me(phone)) == (401, 200)
    assert log_out().status_code == 401
    assert me(log_in()["access_token"]) == 200


def test_ended_logins_are_forgotten_once_they_have_expired(visitor, db, log_in):
    db.add(EndedLogin(token_id="old", forget_after=datetime.now(UTC) - timedelta(seconds=1)))
    db.commit()
    token = log_in()["access_token"]
    visitor.post(f"{ADMIN}/me/logout", headers={"Authorization": f"Bearer {token}"})
    assert "old" not in db.scalars(select(EndedLogin.token_id)).all()
