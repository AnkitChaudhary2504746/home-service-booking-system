"""Which WhatsApp customer is logged in. Stored in the database, so that a restart ends no login."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Protocol

from sqlalchemy import DateTime, LargeBinary, String, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.core.database import Base, SessionLocal
from app.core.rate_limits import keyed_hash
from assistant.backend import BackendUnavailable


class WhatsAppLogin(Base):
    """The access token of one customer. Whoever reads only the database can use none of this: the
    customer is a keyed hash, and the token is encrypted with a key that is not stored."""

    __tablename__ = "whatsapp_logins"

    customer: Mapped[str] = mapped_column(String(64), primary_key=True)
    token: Mapped[bytes] = mapped_column(LargeBinary)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class Logins(Protocol):
    def get(self, customer: str) -> str | None: ...
    def save(self, customer: str, token: str, expires_at: datetime) -> None: ...
    def delete(self, customer: str) -> None: ...


class MemoryLogins:
    """For the test chat in the terminal: forgotten when it ends."""

    def __init__(self) -> None:
        self._tokens: dict[str, str] = {}

    def get(self, customer: str) -> str | None:
        return self._tokens.get(customer)

    def save(self, customer: str, token: str, expires_at: datetime) -> None:
        self._tokens[customer] = token

    def delete(self, customer: str) -> None:
        self._tokens.pop(customer, None)


class DatabaseLogins:
    def __init__(self, open_session: Callable[[], Session] = SessionLocal) -> None:
        self._open_session = open_session

    def get(self, customer: str) -> str | None:
        with self._session() as db:
            return db.scalar(
                select(func.pgp_sym_decrypt(WhatsAppLogin.token, _key(customer))).where(
                    WhatsAppLogin.customer == _hash(customer),
                    WhatsAppLogin.expires_at > datetime.now(UTC),
                )
            )

    def save(self, customer: str, token: str, expires_at: datetime) -> None:
        row = insert(WhatsAppLogin).values(
            customer=_hash(customer),
            token=func.pgp_sym_encrypt(token, _key(customer)),
            expires_at=expires_at,
        )
        with self._session() as db:
            db.execute(delete(WhatsAppLogin).where(WhatsAppLogin.expires_at <= datetime.now(UTC)))
            db.execute(
                row.on_conflict_do_update(
                    index_elements=[WhatsAppLogin.customer],
                    set_={"token": row.excluded.token, "expires_at": row.excluded.expires_at},
                )
            )
            db.commit()

    def delete(self, customer: str) -> None:
        with self._session() as db:
            db.execute(delete(WhatsAppLogin).where(WhatsAppLogin.customer == _hash(customer)))
            db.commit()

    @contextmanager
    def _session(self) -> Iterator[Session]:
        try:
            with self._open_session() as db:
                yield db
        except SQLAlchemyError as exc:  # Its text can contain the key, so it is not passed on.
            raise BackendUnavailable(f"database: {type(exc).__name__}") from None


def _hash(customer: str) -> str:
    return keyed_hash(f"whatsapp customer {customer}")


def _key(customer: str) -> str:
    """A key of its own for every customer, made from our secret key and their WhatsApp ID."""
    return keyed_hash(f"whatsapp token {customer}")
