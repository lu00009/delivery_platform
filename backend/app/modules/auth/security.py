"""Secrets for authentication: OTP codes, access JWTs, refresh tokens, passwords."""

import asyncio
import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import Settings
from app.core.errors import Unauthorized
from app.modules.users.models import UserRole

OTP_LENGTH = 6
ACCESS_TOKEN_TTL = timedelta(minutes=15)
REFRESH_TOKEN_TTL = timedelta(days=30)
REFRESH_TOKEN_BYTES = 32
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_TYPE = "access"  # noqa: S105 (a claim value, not a secret)


class InvalidToken(Unauthorized):
    default_code = "INVALID_TOKEN"
    default_message = "The access token is invalid."


class TokenExpired(Unauthorized):
    default_code = "TOKEN_EXPIRED"
    default_message = "The access token has expired."


# ---------------------------------------------------------------------------
# OTP


def generate_otp_code() -> str:
    return f"{secrets.randbelow(10**OTP_LENGTH):0{OTP_LENGTH}d}"


def hash_otp(settings: Settings, *, purpose: str, phone: str, code: str) -> str:
    """Keyed hash, so a leaked Redis dump cannot be brute-forced offline."""
    key = settings.otp_hash_secret.get_secret_value().encode()
    message = f"{purpose}:{phone}:{code}".encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()


# ---------------------------------------------------------------------------
# Access tokens (JWT)


@dataclass(frozen=True)
class AccessClaims:
    user_id: uuid.UUID
    role: UserRole


def create_access_token(
    settings: Settings, *, user_id: uuid.UUID, role: UserRole, now: datetime
) -> str:
    payload = {
        "sub": str(user_id),
        "role": role.value,
        "type": ACCESS_TOKEN_TYPE,
        "iat": now,
        "exp": now + ACCESS_TOKEN_TTL,
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(
        payload, settings.jwt_access_secret.get_secret_value(), algorithm=JWT_ALGORITHM
    )


def decode_access_token(settings: Settings, token: str) -> AccessClaims:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_access_secret.get_secret_value(),
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "exp", "iat", "type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenExpired() from exc
    except jwt.InvalidTokenError as exc:
        raise InvalidToken() from exc
    if payload.get("type") != ACCESS_TOKEN_TYPE:
        raise InvalidToken()
    try:
        return AccessClaims(user_id=uuid.UUID(payload["sub"]), role=UserRole(payload["role"]))
    except (KeyError, ValueError) as exc:
        raise InvalidToken() from exc


# ---------------------------------------------------------------------------
# Refresh tokens (opaque)


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(REFRESH_TOKEN_BYTES)


def hash_refresh_token(token: str) -> str:
    # 256 random bits: a plain, unkeyed hash cannot be brute-forced.
    return hashlib.sha256(token.encode()).hexdigest()


# ---------------------------------------------------------------------------
# Passwords (argon2id)

_password_hasher = PasswordHasher()


async def hash_password(password: str) -> str:
    # argon2 is deliberately slow; keep it off the event loop.
    return await asyncio.to_thread(_password_hasher.hash, password)


@lru_cache
def _dummy_hash() -> str:
    return _password_hasher.hash(secrets.token_urlsafe(16))


async def verify_password(password_hash: str | None, password: str) -> bool:
    """Check ``password``. With no hash, still spend the same time (no user enumeration)."""

    def verify() -> bool:
        try:
            return _password_hasher.verify(password_hash or _dummy_hash(), password)
        except (VerificationError, InvalidHashError):
            return False

    return await asyncio.to_thread(verify) and password_hash is not None


def password_needs_rehash(password_hash: str) -> bool:
    return _password_hasher.check_needs_rehash(password_hash)
