"""Database engine, session handling and the base class for all tables."""

from collections.abc import Iterator, Mapping
from datetime import datetime
from enum import StrEnum
from typing import Annotated

from fastapi import Depends
from sqlalchemy import DateTime, Enum, MetaData, create_engine, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from app.core.config import get_settings
from app.core.exceptions import ConflictError

engine = create_engine(get_settings().database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    # Predictable constraint names keep migrations readable and reversible.
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_name)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


class TimestampMixin:
    """Adds created_at and updated_at, both filled in automatically."""

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


def text_enum(choices: type[StrEnum], length: int) -> Enum:
    """Store a choice as plain text, so adding a new one needs no database migration."""
    return Enum(
        choices,
        native_enum=False,
        length=length,
        values_callable=lambda options: [option.value for option in options],
    )


def get_db() -> Iterator[Session]:
    """Give each request its own session and always close it afterwards."""
    with SessionLocal() as session:
        yield session


def commit_or_conflict(db: Session, conflict_messages: Mapping[str, str]) -> None:
    """Save the changes, turning a broken uniqueness rule into a clear ConflictError.

    `conflict_messages` maps a database constraint name to the message for the user.
    The database decides whether a value is taken. Checking first with a query would let
    two simultaneous requests both pass the check.
    """
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        message = conflict_messages.get(exc.orig.diag.constraint_name)
        if message is None:
            raise
        raise ConflictError(message) from exc


DbSession = Annotated[Session, Depends(get_db)]
