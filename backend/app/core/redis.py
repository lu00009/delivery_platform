from functools import lru_cache

from redis.asyncio import Redis

from app.core.config import get_settings

REDIS_TIMEOUT_SECONDS = 5.0


@lru_cache
def get_redis() -> Redis:
    """Process-wide Redis client. Creating it does not open a connection."""
    return Redis.from_url(
        get_settings().redis_url,
        socket_connect_timeout=REDIS_TIMEOUT_SECONDS,
        socket_timeout=REDIS_TIMEOUT_SECONDS,
    )
