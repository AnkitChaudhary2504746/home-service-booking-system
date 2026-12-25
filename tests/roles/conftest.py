from datetime import UTC, datetime, timedelta

import pytest

from app.modules.admins.models import Admin
from app.modules.admins.security import TokenData, create_token
from tests.helpers import ADMIN


@pytest.fixture
def create_role(client):
    def _create(name="Reception", **permissions):
        response = client.post(f"{ADMIN}/roles", json={"name": name, "permissions": permissions})
        assert response.status_code == 201, response.text
        return response.json()

    return _create


@pytest.fixture
def person(db, create_role):
    """Somebody with a role that allows exactly these things, and nothing else."""

    def _person(email="person@example.com", role=None, **permissions):
        role = role or create_role(name=f"Role of {email}", **permissions)
        admin = Admin(name="Person", email=email, password_hash="-", role_id=role["id"])
        db.add(admin)
        db.commit()
        token = create_token(TokenData(admin.id, 1), datetime.now(UTC) + timedelta(hours=1))
        return {"id": admin.id, "role": role, "headers": {"Authorization": f"Bearer {token}"}}

    return _person
