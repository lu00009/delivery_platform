"""Parcel quotes in Redis for ``QUOTE_TTL_SECONDS``: the exact price ``POST /parcels`` uses.

A quote exists only in Redis, so a Redis error is a 502
``EXTERNAL_SERVICE_ERROR`` rather than a silent fallback. A quote is used
once: ``consume`` deletes it atomically, so two requests cannot both create
a parcel from it.
"""

import uuid
from datetime import datetime

import structlog
from pydantic import BaseModel, ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.errors import ExternalServiceError
from app.modules.couriers.models import VehicleType
from app.modules.parcels.models import ParcelSize

logger = structlog.get_logger(__name__)

QUOTE_TTL_SECONDS = 600
KEY_PREFIX = "parcels:quote:"


class QuotedPoint(BaseModel):
    latitude: float
    longitude: float


class StoredParcelQuote(BaseModel):
    quote_id: uuid.UUID
    sender_user_id: uuid.UUID
    expires_at: datetime
    size: ParcelSize
    pickup: QuotedPoint
    dropoff: QuotedPoint
    distance_m: int
    base_fee_santim: int
    distance_fee_santim: int
    total_santim: int
    courier_earning_santim: int
    commission_santim: int
    settings_version: int
    eligible_vehicle_types: list[VehicleType]


def _key(quote_id: uuid.UUID) -> str:
    return f"{KEY_PREFIX}{quote_id}"


async def save(redis: Redis, quote: StoredParcelQuote) -> None:
    try:
        await redis.set(_key(quote.quote_id), quote.model_dump_json(), ex=QUOTE_TTL_SECONDS)
    except RedisError as exc:
        logger.error("parcel_quote_write_failed", error=type(exc).__name__)
        raise ExternalServiceError() from exc


async def load(redis: Redis, quote_id: uuid.UUID) -> StoredParcelQuote | None:
    try:
        raw = await redis.get(_key(quote_id))
    except RedisError as exc:
        logger.error("parcel_quote_read_failed", error=type(exc).__name__)
        raise ExternalServiceError() from exc
    if raw is None:
        return None
    try:
        return StoredParcelQuote.model_validate_json(raw)
    except ValidationError:
        logger.warning("parcel_quote_invalid")
        return None


async def consume(redis: Redis, quote_id: uuid.UUID) -> bool:
    """Delete the quote; True only for the one caller that deleted it."""
    try:
        deleted = await redis.delete(_key(quote_id))
    except RedisError as exc:
        logger.error("parcel_quote_delete_failed", error=type(exc).__name__)
        raise ExternalServiceError() from exc
    return bool(deleted)
