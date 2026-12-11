"""Celery tasks of the orders module."""

import asyncio

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.redis import REDIS_TIMEOUT_SECONDS
from app.modules.orders import outbox
from app.worker import celery_app

RELAY_TASK_NAME = "orders.relay_order_events"


async def _relay() -> int:
    # Each task run has its own event loop (asyncio.run), so it cannot reuse the
    # API's pooled engine or Redis client: connections belong to one loop.
    settings = get_settings()
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    redis = Redis.from_url(
        settings.redis_url,
        socket_connect_timeout=REDIS_TIMEOUT_SECONDS,
        socket_timeout=REDIS_TIMEOUT_SECONDS,
    )
    try:
        return await outbox.relay_all(
            async_sessionmaker(engine, expire_on_commit=False),
            outbox.RedisEventPublisher(redis),
        )
    finally:
        await redis.aclose()
        await engine.dispose()


@celery_app.task(name=RELAY_TASK_NAME, ignore_result=True)  # type: ignore[untyped-decorator]
def relay_order_events() -> int:
    """Publish unprocessed ``order_events`` to Redis. Runs every 2 s and after each commit."""
    return asyncio.run(_relay())
