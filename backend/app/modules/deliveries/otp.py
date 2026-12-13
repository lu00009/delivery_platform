"""The 4-digit delivery code (SRS rule 15: delivered only with the right code).

Generated when the courier picks the order up. The order keeps only an HMAC
of it (``orders.delivery_otp_hash``, keyed with ``OTP_HASH_SECRET`` and bound
to the order id); the courier must get the code from the customer. The plain
code is kept in Redis (``DeliveryOtpStore``) only so the customer's order
detail can show it, and only while the order is ``picked_up`` or
``on_the_way``. It is never logged.

``MAX_ATTEMPTS`` wrong codes lock the delivery: the courier must contact
support and the order is flagged for an admin.
"""

import hashlib
import hmac
import secrets
import uuid
from typing import Final

from redis.asyncio import Redis

from app.core.config import Settings

CODE_LENGTH: Final = 4
MAX_ATTEMPTS: Final = 5
# Longer than any delivery; the code is shown only while the order is on its way anyway.
CODE_TTL_SECONDS: Final = 24 * 60 * 60


def generate_code() -> str:
    return f"{secrets.randbelow(10**CODE_LENGTH):0{CODE_LENGTH}d}"


def hash_code(settings: Settings, order_id: uuid.UUID, code: str) -> str:
    key = settings.otp_hash_secret.get_secret_value().encode()
    return hmac.new(key, f"delivery:{order_id}:{code}".encode(), hashlib.sha256).hexdigest()


def verify(settings: Settings, order_id: uuid.UUID, code: str, code_hash: str | None) -> bool:
    if code_hash is None:
        return False
    return hmac.compare_digest(hash_code(settings, order_id, code), code_hash)


def _key(order_id: uuid.UUID) -> str:
    return f"orders:delivery_otp:{order_id}"


class DeliveryOtpStore:
    """The plain codes, for the customer's eyes only."""

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def save(self, order_id: uuid.UUID, code: str) -> None:
        await self._redis.set(_key(order_id), code, ex=CODE_TTL_SECONDS)

    async def get(self, order_id: uuid.UUID) -> str | None:
        raw = await self._redis.get(_key(order_id))
        if raw is None:
            return None
        return raw.decode() if isinstance(raw, bytes) else str(raw)
