"""Redis cache of the settings in force, for 60 s.

The cache is an optimisation only: a Redis error or an unreadable entry is
logged and the caller falls back to the database.
"""

import structlog
from pydantic import ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.modules.platform_settings.schemas import PlatformSettingsSnapshot

logger = structlog.get_logger(__name__)

CACHE_KEY = "platform_settings:current"
CACHE_TTL_SECONDS = 60


async def read(redis: Redis) -> PlatformSettingsSnapshot | None:
    try:
        raw = await redis.get(CACHE_KEY)
    except RedisError as exc:
        logger.warning("platform_settings_cache_read_failed", error=type(exc).__name__)
        return None
    if raw is None:
        return None
    try:
        return PlatformSettingsSnapshot.model_validate_json(raw)
    except ValidationError:
        logger.warning("platform_settings_cache_entry_invalid")
        return None


async def write(redis: Redis, snapshot: PlatformSettingsSnapshot) -> None:
    try:
        await redis.set(CACHE_KEY, snapshot.model_dump_json(), ex=CACHE_TTL_SECONDS)
    except RedisError as exc:
        logger.warning("platform_settings_cache_write_failed", error=type(exc).__name__)


async def invalidate(redis: Redis) -> None:
    try:
        await redis.delete(CACHE_KEY)
    except RedisError as exc:
        # The entry expires within CACHE_TTL_SECONDS anyway.
        logger.warning("platform_settings_cache_invalidate_failed", error=type(exc).__name__)
