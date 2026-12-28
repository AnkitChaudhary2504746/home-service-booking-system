"""Database queries for admins. No business rules here."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.modules.admins.models import Admin, EndedLogin


class AdminRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def add(self, admin: Admin) -> None:
        self._db.add(admin)

    def get(self, admin_id: int) -> Admin | None:
        return self._db.get(Admin, admin_id)

    def get_for_update(self, admin_id: int) -> Admin | None:
        return self._db.get(Admin, admin_id, with_for_update=True)

    def get_by_email(self, email: str) -> Admin | None:
        return self._db.scalar(select(Admin).where(func.lower(Admin.email) == email.lower()))

    def get_by_email_for_update(self, email: str) -> Admin | None:
        return self._db.scalar(
            select(Admin)
            .where(func.lower(Admin.email) == email.lower())
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    def has_ended(self, token_id: str) -> bool:
        return self._db.get(EndedLogin, token_id) is not None

    def end_login(self, token_id: str, *, forget_after: datetime, now: datetime) -> None:
        """Logging out twice is no mistake. Rows that are no longer needed are removed here."""
        self._db.execute(delete(EndedLogin).where(EndedLogin.forget_after < now))
        self._db.execute(
            insert(EndedLogin)
            .values(token_id=token_id, forget_after=forget_after)
            .on_conflict_do_nothing()
        )

    def list(self, *, limit: int, offset: int) -> tuple[Sequence[Admin], int]:
        """Return one page of admins and the total number."""
        total = self._db.scalar(select(func.count()).select_from(Admin)) or 0
        admins = self._db.scalars(
            select(Admin).order_by(func.lower(Admin.name), Admin.id).limit(limit).offset(offset)
        ).all()
        return admins, total
