import hashlib
import secrets
import time
import uuid
from collections import defaultdict
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from .settings import settings

ACCESS_TTL = timedelta(minutes=15)
REFRESH_TTL = timedelta(days=30)
INVITE_TTL = timedelta(days=7)

_hasher = PasswordHasher()  # argon2id with the library's recommended parameters
_DUMMY_HASH = _hasher.hash("unused")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    """With no user (hash None) it still runs a verify, so a wrong username takes as long as a wrong password."""
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def new_secret() -> str:
    return secrets.token_urlsafe(32)


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def access_token(user_id: uuid.UUID) -> str:
    now = datetime.now(UTC)
    return jwt.encode({"sub": str(user_id), "iat": now, "exp": now + ACCESS_TTL}, settings.secret_key, "HS256")


def user_id_from(token: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(jwt.decode(token, settings.secret_key, algorithms=["HS256"])["sub"])
    except (jwt.InvalidTokenError, KeyError, ValueError):
        return None


class LoginLimiter:
    """Blocks an IP after too many failed logins within the window.

    shortcut: kept in memory, so it resets on restart and only works with one API process;
    move it to Postgres or Redis if the API ever runs more than one replica."""

    def __init__(self, max_failures: int = 10, window: float = 15 * 60):
        self.max_failures, self.window = max_failures, window
        self._failures: dict[str, list[float]] = defaultdict(list)

    def _recent(self, key: str) -> list[float]:
        now = time.monotonic()
        recent = [t for t in self._failures.pop(key, []) if now - t < self.window]
        if recent:
            self._failures[key] = recent
        return recent

    def blocked(self, key: str) -> bool:
        return len(self._recent(key)) >= self.max_failures

    def fail(self, key: str) -> None:
        self._failures[key] = self._recent(key) + [time.monotonic()]

    def clear(self) -> None:
        self._failures.clear()
