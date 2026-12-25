"""Database queries for roles. No business rules here."""

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.roles.models import Role


class RoleRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def add(self, role: Role) -> None:
        self._db.add(role)

    def delete(self, role: Role) -> None:
        self._db.delete(role)

    def get(self, role_id: int) -> Role | None:
        return self._db.get(Role, role_id)

    def get_full_access(self, *, lock: bool = False) -> Role:
        query = select(Role).where(Role.full_access)
        return self._db.scalars(query.with_for_update() if lock else query).one()

    def list(self) -> Sequence[Role]:
        """The role with full access first, then by name."""
        return self._db.scalars(
            select(Role).order_by(Role.full_access.desc(), func.lower(Role.name))
        ).all()
