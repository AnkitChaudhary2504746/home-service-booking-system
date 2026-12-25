"""Password hashing and login tokens. Plain Python: no database and no HTTP."""

import secrets
from dataclasses import dataclass, field
from datetime import datetime

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings

ALGORITHM = "HS256"

# OWASP's recommended Argon2id settings: slow for an attacker, light enough for our server.
_hasher = PasswordHasher(time_cost=2, memory_cost=19_456, parallelism=1)
_UNUSED_HASH = _hasher.hash("nobody has this password")


@dataclass(frozen=True, slots=True)
class TokenData:
    admin_id: int
    token_version: int
    # Different for every login, so that one can be ended without the others.
    token_id: str = field(default_factory=lambda: secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def check_password(password: str, password_hash: str | None) -> bool:
    """Pass None when there is no account.

    The same work is done anyway, so the response time does not reveal which emails exist.
    """
    try:
        matches = _hasher.verify(password_hash or _UNUSED_HASH, password)
    except (VerificationError, InvalidHashError):
        return False
    return matches and password_hash is not None


def create_token(data: TokenData, expires_at: datetime) -> str:
    return jwt.encode(
        {
            "sub": str(data.admin_id),
            "ver": data.token_version,
            "jti": data.token_id,
            "exp": expires_at,
        },
        get_settings().secret_key.get_secret_value(),
        algorithm=ALGORITHM,
    )


def read_token(token: str) -> TokenData | None:
    """Return what the token says, or None if it is forged, damaged or expired."""
    try:
        claims = jwt.decode(
            token,
            get_settings().secret_key.get_secret_value(),
            algorithms=[ALGORITHM],
            options={"require": ["sub", "ver", "jti", "exp"]},
        )
        return TokenData(
            admin_id=int(claims["sub"]), token_version=int(claims["ver"]), token_id=claims["jti"]
        )
    except (jwt.InvalidTokenError, TypeError, ValueError):
        return None
