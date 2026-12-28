"""Limits per visitor: how often one address may book, log in or ask for a code.

The counts are kept in PostgreSQL, so they survive a restart and are shared by all server
processes. A visitor is an internet address. Only a keyed hash of it is stored, and it is removed
once it no longer counts.
"""

import hashlib
import hmac
import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from ipaddress import IPv6Address, ip_address
from typing import Annotated

from fastapi import Depends, Request, status
from sqlalchemy import DateTime, String, case, delete, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.core.config import get_settings
from app.core.database import Base, DbSession
from app.core.exceptions import TooManyRequestsError
from app.core.schemas import ErrorResponse


@dataclass(frozen=True)
class Limit:
    action: str
    requests: int
    per: timedelta


# Safety limits, not business settings. Many mobile phones can share one address, so they leave
# room for several honest customers at the same time.
BOOK = Limit("book", 10, timedelta(hours=1))
SEND_CODE = Limit("send_code", 10, timedelta(hours=1))
TRY_CODE = Limit("try_code", 30, timedelta(hours=1))
ADMIN_LOGIN = Limit("admin_login", 20, timedelta(minutes=15))

# Shown in the API docs of every endpoint with a limit.
TOO_MANY_REQUESTS = {status.HTTP_429_TOO_MANY_REQUESTS: {"model": ErrorResponse}}


class VisitorRequests(Base):
    """How often one visitor did one thing since the count began."""

    __tablename__ = "visitor_requests"

    action: Mapped[str] = mapped_column(String(30), primary_key=True)
    visitor: Mapped[str] = mapped_column(String(64), primary_key=True)
    count: Mapped[int]
    resets_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class RateLimiter:
    """Counts the requests of the visitor who sent this one."""

    def __init__(self, db: DbSession, request: Request) -> None:
        self._db: Session = db
        self._visitor = hash_visitor(request.client.host if request.client else "unknown")

    def count(self, limit: Limit) -> None:
        """Count this request, and refuse it if there were too many.

        Saved at once, so that it also counts if the request fails later on.
        """
        now = datetime.now(UTC)
        count, resets_at = self._add_one(limit, now)
        if count == 1:
            self._forget_old_counts(now)
        self._db.commit()
        if count > limit.requests:
            raise TooManyRequestsError(math.ceil((resets_at - now).total_seconds()))

    def forget(self, limit: Limit) -> None:
        """Start again for this visitor. The caller saves it."""
        self._db.execute(
            delete(VisitorRequests).where(
                VisitorRequests.action == limit.action, VisitorRequests.visitor == self._visitor
            )
        )

    def _add_one(self, limit: Limit, now: datetime) -> tuple[int, datetime]:
        """One statement, so that requests arriving together are all counted."""
        row = insert(VisitorRequests).values(
            action=limit.action, visitor=self._visitor, count=1, resets_at=now + limit.per
        )
        is_over = VisitorRequests.resets_at <= now
        count, resets_at = self._db.execute(
            row.on_conflict_do_update(
                index_elements=[VisitorRequests.action, VisitorRequests.visitor],
                set_={
                    "count": case((is_over, 1), else_=VisitorRequests.count + 1),
                    "resets_at": case(
                        (is_over, row.excluded.resets_at), else_=VisitorRequests.resets_at
                    ),
                },
            ).returning(VisitorRequests.count, VisitorRequests.resets_at)
        ).one()
        return count, resets_at

    def _forget_old_counts(self, now: datetime) -> None:
        """Rows that another request is using are skipped, so nobody waits for anybody here."""
        key = tuple_(VisitorRequests.action, VisitorRequests.visitor)
        old = (
            select(VisitorRequests.action, VisitorRequests.visitor)
            .where(VisitorRequests.resets_at <= now)
            .with_for_update(skip_locked=True)
        )
        self._db.execute(
            delete(VisitorRequests).where(key.in_(old)).execution_options(synchronize_session=False)
        )


Limits = Annotated[RateLimiter, Depends()]


def forget_for_everybody(db: Session, limit: Limit) -> None:
    """Start again for all visitors. The caller saves it."""
    db.execute(delete(VisitorRequests).where(VisitorRequests.action == limit.action))


def hash_visitor(address: str) -> str:
    return keyed_hash(_network(address))


def keyed_hash(text: str) -> str:
    """The same text always gives the same hash, but nobody can work out the text from it."""
    key = get_settings().secret_key.get_secret_value().encode()
    return hmac.new(key, text.encode(), hashlib.sha256).hexdigest()


def _network(address: str) -> str:
    """One IPv6 customer owns a whole /64 network, and could use a new address each time."""
    try:
        ip = ip_address(address)
    except ValueError:
        return address
    if isinstance(ip, IPv6Address):
        if ip.ipv4_mapped:
            return str(ip.ipv4_mapped)
        return str(IPv6Address(int(ip) >> 64 << 64))
    return str(ip)
