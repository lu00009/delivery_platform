"""Grace window for concurrent refreshes of the same token.

A client that sends two refreshes at once (two tabs, a retried request after a
timeout) presents the same refresh token twice. The first rotates it; without
a grace window the second looks like reuse of a stolen token and ends the whole
session family. Instead, for ``REFRESH_REUSE_GRACE_SECONDS`` after a rotation,
the rotated token may fetch the very pair its rotation issued, as long as that
pair's refresh token has not been used yet.

The pair is kept in Redis only, under the old token's hash, for the grace
window. It is encrypted with AES-GCM under a key derived from the *old token
itself* and the refresh-token secret: the database stores only token hashes
and Redis only ciphertext, so neither a database dump nor a Redis dump (nor
both) yields a usable token. Only a client presenting the old token, which it
already holds, can decrypt it.
"""

import hashlib
import hmac
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from redis.asyncio import Redis

from app.core.config import Settings
from app.modules.auth.schemas import TokenPairOut

KEY_PREFIX = "auth:refresh_grace:"
NONCE_BYTES = 12


def grace_key(token_hash: str) -> str:
    return KEY_PREFIX + token_hash


def _cipher(settings: Settings, old_token: str) -> AESGCM:
    key = hmac.new(
        settings.jwt_refresh_secret.get_secret_value().encode(),
        b"refresh-grace:" + old_token.encode(),
        hashlib.sha256,
    ).digest()
    return AESGCM(key)


async def remember(
    redis: Redis, settings: Settings, *, old_token: str, old_hash: str, pair: TokenPairOut
) -> None:
    """Keep ``pair`` (the rotation of ``old_token``) encrypted for the grace window."""
    seconds = settings.refresh_reuse_grace_seconds
    if seconds <= 0:
        return
    nonce = os.urandom(NONCE_BYTES)
    sealed = _cipher(settings, old_token).encrypt(
        nonce, pair.model_dump_json().encode(), old_hash.encode()
    )
    await redis.set(grace_key(old_hash), nonce + sealed, ex=seconds)


async def recall(
    redis: Redis, settings: Settings, *, old_token: str, old_hash: str
) -> TokenPairOut | None:
    """The pair ``old_token``'s rotation issued, or None if expired, absent or not decryptable."""
    blob = await redis.get(grace_key(old_hash))
    if not isinstance(blob, bytes) or len(blob) <= NONCE_BYTES:
        return None
    try:
        plain = _cipher(settings, old_token).decrypt(
            blob[:NONCE_BYTES], blob[NONCE_BYTES:], old_hash.encode()
        )
    except InvalidTag:
        return None
    return TokenPairOut.model_validate_json(plain)


async def forget(redis: Redis, old_hash: str) -> None:
    await redis.delete(grace_key(old_hash))
