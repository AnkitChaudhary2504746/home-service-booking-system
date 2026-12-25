"""Database queries for customer logins. No business rules here."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.accounts.models import CustomerLogin


class CustomerLoginRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def lock_email(self, email: str) -> None:
        """Make simultaneous attempts for one address wait for each other.

        There may be no row yet that could be locked, so PostgreSQL locks a number made from
        the address. The lock ends with the transaction.
        """
        self._db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(email, 0))))

    def add(self, login: CustomerLogin) -> None:
        self._db.add(login)

    def list_since(self, email: str, since: datetime) -> Sequence[CustomerLogin]:
        """Codes created after a moment, newest first."""
        return self._db.scalars(
            select(CustomerLogin)
            .where(CustomerLogin.email == email, CustomerLogin.created_at > since)
            .order_by(CustomerLogin.id.desc())
        ).all()

    def get_latest(self, email: str) -> CustomerLogin | None:
        return self._db.scalar(
            select(CustomerLogin)
            .where(CustomerLogin.email == email)
            .order_by(CustomerLogin.id.desc())
            .limit(1)
        )

    def find_token(self, token_hash: str, now: datetime) -> CustomerLogin | None:
        """The login with this token, if it has not expired."""
        return self._db.scalar(
            select(CustomerLogin).where(
                CustomerLogin.token_hash == token_hash, CustomerLogin.token_expires_at > now
            )
        )
