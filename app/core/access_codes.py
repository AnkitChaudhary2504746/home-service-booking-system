"""Codes sent by email, and the access tokens customers get in exchange for them.

Used for logging in and for opening a single booking. Only hashes are stored, so reading the
database does not give access to anything.
"""

import hashlib
import hmac
import secrets
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Annotated

from pydantic import StringConstraints
from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

CODE_VALID_FOR = timedelta(minutes=10)
MAX_FAILED_ATTEMPTS = 5
WAIT_BETWEEN_CODES = timedelta(minutes=1)
MAX_CODES_PER_HOUR = 5

AccessCode = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9]{6}$")]


class AccessCodeMixin:
    """One emailed code and, once it has been used, the access token it gave."""

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    code_hash: Mapped[str] = mapped_column(String(64))
    code_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    failed_attempts: Mapped[int] = mapped_column(server_default="0")
    token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    def set_new_code(self, now: datetime) -> str:
        """Returns the code itself, which is never stored."""
        code = f"{secrets.randbelow(1_000_000):06d}"
        self.created_at = now
        self.code_hash = hash_secret(code)
        self.code_expires_at = now + CODE_VALID_FOR
        return code

    def can_be_used(self, now: datetime) -> bool:
        return (
            self.token_hash is None
            and self.code_expires_at > now
            and self.failed_attempts < MAX_FAILED_ATTEMPTS
        )

    def redeem(self, code: str, now: datetime, token_valid_for: timedelta) -> str | None:
        """Swap a correct code for a token. A wrong one is counted, and gives nothing."""
        if not self.can_be_used(now):
            return None
        if not hmac.compare_digest(self.code_hash, hash_secret(code)):
            self.failed_attempts += 1
            return None
        token = secrets.token_urlsafe(32)
        self.token_hash = hash_secret(token)
        self.token_expires_at = now + token_valid_for
        return token


def hash_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def may_send_code(last_hour: Sequence[AccessCodeMixin], now: datetime) -> bool:
    """Keeps strangers from flooding a mailbox. `last_hour` is sorted, newest first."""
    if len(last_hour) >= MAX_CODES_PER_HOUR:
        return False
    return not last_hour or last_hour[0].created_at <= now - WAIT_BETWEEN_CODES
