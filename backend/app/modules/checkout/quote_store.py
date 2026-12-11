"""Quotes in Redis for ``QUOTE_TTL_SECONDS``: the exact numbers ``/checkout/place`` must match.

Unlike the settings cache, a quote exists only in Redis, so a Redis error is
a 502 ``EXTERNAL_SERVICE_ERROR`` rather than a silent fallback.
"""

import uuid
from datetime import datetime

import structlog
from pydantic import BaseModel, ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.errors import ExternalServiceError

logger = structlog.get_logger(__name__)

QUOTE_TTL_SECONDS = 600
KEY_PREFIX = "checkout:quote:"


class QuotedLine(BaseModel):
    item_id: uuid.UUID
    product_id: uuid.UUID
    quantity: int
    option_ids: list[uuid.UUID]
    unit_price_santim: int


class QuotedGroup(BaseModel):
    merchant_id: uuid.UUID
    distance_m: int
    subtotal_santim: int
    delivery_fee_santim: int
    service_fee_santim: int
    discount_santim: int
    total_santim: int


class QuoteNumbers(BaseModel):
    """Everything a placed checkout must reproduce exactly; compared with ``==``."""

    address_id: uuid.UUID
    promo_code_id: uuid.UUID | None
    settings_version: int
    lines: list[QuotedLine]
    groups: list[QuotedGroup]


class StoredQuote(BaseModel):
    quote_id: uuid.UUID
    customer_id: uuid.UUID
    expires_at: datetime
    numbers: QuoteNumbers


def _key(quote_id: uuid.UUID) -> str:
    return f"{KEY_PREFIX}{quote_id}"


async def save(redis: Redis, quote: StoredQuote) -> None:
    try:
        await redis.set(_key(quote.quote_id), quote.model_dump_json(), ex=QUOTE_TTL_SECONDS)
    except RedisError as exc:
        logger.error("checkout_quote_write_failed", error=type(exc).__name__)
        raise ExternalServiceError() from exc


async def load(redis: Redis, quote_id: uuid.UUID) -> StoredQuote | None:
    try:
        raw = await redis.get(_key(quote_id))
    except RedisError as exc:
        logger.error("checkout_quote_read_failed", error=type(exc).__name__)
        raise ExternalServiceError() from exc
    if raw is None:
        return None
    try:
        return StoredQuote.model_validate_json(raw)
    except ValidationError:
        logger.warning("checkout_quote_invalid")
        return None
