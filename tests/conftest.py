"""Shared test setup: a real PostgreSQL test database, left clean after every test."""

import os
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

# Must be set before the app is imported, so tests never touch the development database.
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://localhost:5432/home_service_test"
)
# Tests must never send real email, whatever the .env file says.
os.environ["EMAIL_DELIVERY"] = "local"
os.environ["SECRET_KEY"] = "only-for-tests-" + "x" * 32
os.environ["EMAIL_WORKER_ENABLED"] = "false"

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import engine, get_db
from app.main import app
from app.modules.accounts.models import CustomerLogin
from app.modules.admins.models import Admin
from app.modules.admins.security import TokenData, create_token, hash_password
from app.modules.roles.service import RoleService
from tests.helpers import ADMIN, ADMIN_EMAIL, ADMIN_PASSWORD, MONDAY

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session", autouse=True)
def database_schema() -> None:
    """Rebuild the tables through the migrations, which tests the migrations too."""
    if not (engine.url.database or "").endswith("_test"):
        pytest.exit("Refusing to run: the test database name must end with '_test'")
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    command.downgrade(config, "base")
    command.upgrade(config, "head")


@pytest.fixture
def db() -> Iterator[Session]:
    """Run each test inside a transaction that is undone at the end."""
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


@pytest.fixture
def visitor(db: Session) -> Iterator[TestClient]:
    """Somebody who is not logged in."""
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture(scope="session")
def admin_password_hash() -> str:
    return hash_password(ADMIN_PASSWORD)  # slow on purpose, so only done once


@pytest.fixture
def admin(db: Session, admin_password_hash: str) -> Admin:
    admin = Admin(
        name="Test Admin",
        email=ADMIN_EMAIL,
        password_hash=admin_password_hash,
        role=RoleService(db).get_full_access_role(),
    )
    db.add(admin)
    db.commit()
    return admin


@pytest.fixture
def client(visitor: TestClient, admin: Admin) -> TestClient:
    """Sends an admin login to admin endpoints only.

    Customer endpoints get none, so the tests also prove that they work without a login.
    """
    data = TokenData(admin_id=admin.id, token_version=admin.token_version)
    token = create_token(data, datetime.now(UTC) + timedelta(hours=1))

    def log_in_to_admin_pages(request):
        if request.url.path.startswith(ADMIN):
            request.headers.setdefault("Authorization", f"Bearer {token}")
        return request

    visitor.auth = log_in_to_admin_pages
    return visitor


@pytest.fixture
def create_category(client: TestClient) -> Callable[..., dict]:
    def _create(name: str = "Plumbing", **overrides: object) -> dict:
        response = client.post(f"{ADMIN}/categories", json={"name": name, **overrides})
        assert response.status_code == 201, response.text
        return response.json()

    return _create


@pytest.fixture
def category(create_category: Callable[..., dict]) -> dict:
    """The category used by a test that does not care which one it is."""
    return create_category("General")


@pytest.fixture
def service_payload(category: dict) -> dict:
    return {
        "name": "Tap repair",
        "description": "Fix a leaking tap.",
        "category_id": category["id"],
        "price": "499.00",
        "duration_minutes": 60,
    }


@pytest.fixture
def create_service(client: TestClient, service_payload: dict) -> Callable[..., dict]:
    """Create a service through the API, overriding only the fields a test cares about."""

    def _create(**overrides: object) -> dict:
        response = client.post(f"{ADMIN}/services", json={**service_payload, **overrides})
        assert response.status_code == 201, response.text
        return response.json()

    return _create


@pytest.fixture
def create_provider(client: TestClient) -> Callable[..., dict]:
    def _create(**overrides: object) -> dict:
        payload = {
            "name": "Test Provider",
            "email": "provider@example.com",
            "mobile_number": "+91 98765-43210",
            **overrides,
        }
        response = client.post(f"{ADMIN}/providers", json=payload)
        assert response.status_code == 201, response.text
        return response.json()

    return _create


@pytest.fixture
def set_hours(client):
    def _set(provider, *periods):
        url = f"{ADMIN}/providers/{provider['id']}/working-hours"
        response = client.put(url, json={"working_hours": list(periods)})
        assert response.status_code == 200, response.text
        return response.json()["working_hours"]

    return _set


@pytest.fixture
def add_time_off(client):
    def _add(provider, starts_at, ends_at, **extra):
        response = client.post(
            f"{ADMIN}/providers/{provider['id']}/time-off",
            json={"starts_at": str(starts_at), "ends_at": str(ends_at), **extra},
        )
        assert response.status_code == 201, response.text
        return response.json()

    return _add


@pytest.fixture
def slots(client):
    """Free start times for customers, such as ["09:00", "09:30"]."""

    def _slots(service, day=MONDAY):
        response = client.get(
            f"/api/v1/services/{service['id']}/available-slots", params={"date": str(day)}
        )
        assert response.status_code == 200, response.text
        return [slot["starts_at"][11:16] for slot in response.json()["slots"]]

    return _slots


@pytest.fixture
def service(create_service):
    return create_service(duration_minutes=60)


@pytest.fixture
def provider(create_provider, service):
    return create_provider(service_ids=[service["id"]])


@pytest.fixture
def booking_form(service: dict) -> dict:
    return {
        "name": "Test Customer",
        "email": "customer@example.com",
        "mobile_number": "+91 98765 00001",
        "service_id": service["id"],
        "issue_description": "The kitchen tap is leaking.",
        "address": "12 Example Street",
        "starts_at": f"{MONDAY}T10:00",
    }


@pytest.fixture
def book(client: TestClient, booking_form: dict) -> Callable[..., dict]:
    """Book like an admin on the phone, overriding only the fields a test cares about."""

    def _book(**overrides: object) -> dict:
        response = client.post(f"{ADMIN}/bookings", json={**booking_form, **overrides})
        assert response.status_code == 201, response.text
        return response.json()

    return _book


@pytest.fixture
def login_as(db: Session) -> Callable[..., dict[str, str]]:
    """The headers of a customer who is logged in, without the emailed code."""

    def _login_as(email: str = "customer@example.com") -> dict[str, str]:
        now = datetime.now(UTC)
        login = CustomerLogin(email=email)
        code = login.set_new_code(now)
        db.add(login)
        db.flush()
        token = login.redeem(code, now, timedelta(days=1))
        db.commit()
        return {"Authorization": f"Bearer {token}"}

    return _login_as


@pytest.fixture
def make_late(db: Session) -> Callable[[dict], None]:
    """Move a booking, so that it should have started ten minutes ago. Only then can it start."""

    def _make_late(booking: dict) -> None:
        db.execute(
            text(
                "UPDATE bookings SET starts_at = now() - interval '10 minutes', "
                "ends_at = now() + interval '50 minutes' WHERE reference = :r"
            ),
            {"r": booking["reference"]},
        )
        db.commit()
        db.expire_all()

    return _make_late


@pytest.fixture
def emails(client: TestClient) -> Callable[..., list[dict]]:
    """The outbox, oldest first."""

    def _emails(**filters: object) -> list[dict]:
        response = client.get(f"{ADMIN}/emails", params={"limit": 100, **filters})
        assert response.status_code == 200, response.text
        return response.json()["items"][::-1]

    return _emails
