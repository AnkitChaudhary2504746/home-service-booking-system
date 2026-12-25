"""Business rules for roles. Knows nothing about HTTP."""

from collections.abc import Sequence

from sqlalchemy.orm import Session

from app.core.database import commit_or_conflict
from app.core.exceptions import ConflictError, NotFoundError
from app.modules.roles.models import UNIQUE_ROLE_NAME_INDEX, Role
from app.modules.roles.repository import RoleRepository
from app.modules.roles.schemas import RoleCreate, RoleUpdate

CONFLICT_MESSAGES = {
    UNIQUE_ROLE_NAME_INDEX: "A role with this name already exists",
    "fk_admins_role_id_roles": "Some people still have this role. Give them another one first",
}


class RoleService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._roles = RoleRepository(db)

    def list_roles(self) -> Sequence[Role]:
        return self._roles.list()

    def get_role(self, role_id: int) -> Role:
        role = self._roles.get(role_id)
        if role is None:
            raise NotFoundError("Role not found")
        return role

    def get_full_access_role(self, *, lock: bool = False) -> Role:
        return self._roles.get_full_access(lock=lock)

    def create_role(self, data: RoleCreate) -> Role:
        role = Role(name=data.name, permissions=data.permissions.model_dump(mode="json"))
        self._roles.add(role)
        self._commit()
        return role

    def update_role(self, role_id: int, data: RoleUpdate) -> Role:
        """Counts from the next request on: permissions are read from the database every time."""
        role = self._get_changeable(role_id)
        if data.name is not None:
            role.name = data.name
        if data.permissions is not None:
            role.permissions = data.permissions.model_dump(mode="json")
        self._commit()
        return role

    def delete_role(self, role_id: int) -> None:
        self._roles.delete(self._get_changeable(role_id))
        self._commit()

    def _get_changeable(self, role_id: int) -> Role:
        role = self.get_role(role_id)
        if role.full_access:
            raise ConflictError(f"The role {role.name} always has full access")
        return role

    def _commit(self) -> None:
        commit_or_conflict(self._db, CONFLICT_MESSAGES)
