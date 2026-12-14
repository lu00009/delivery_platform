"""Celery tasks of the orders module."""

import asyncio
import uuid
from datetime import UTC, datetime

from redis.asyncio import Redis
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.redis import REDIS_TIMEOUT_SECONDS
from app.modules.notifications.enqueue import enqueue_for_event
from app.modules.orders import outbox, service
from app.modules.orders.accept_timeout import ACCEPT_TIMEOUT_TASK
from app.modules.payments.providers import build_provider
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
            after_publish=enqueue_for_event,
        )
    finally:
        await redis.aclose()
        await engine.dispose()


@celery_app.task(name=RELAY_TASK_NAME, ignore_result=True)  # type: ignore[untyped-decorator]
def relay_order_events() -> int:
    """Publish unprocessed ``order_events`` to Redis and queue their push notifications.

    Runs every 2 s and after each commit.
    """
    return asyncio.run(_relay())


async def _expire_unaccepted(order_id: uuid.UUID) -> bool:
    settings = get_settings()
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    redis = Redis.from_url(
        settings.redis_url,
        socket_connect_timeout=REDIS_TIMEOUT_SECONDS,
        socket_timeout=REDIS_TIMEOUT_SECONDS,
    )
    try:
        return await service.expire_unaccepted(
            async_sessionmaker(engine, expire_on_commit=False),
            build_provider(settings, redis),
            order_id,
            datetime.now(UTC),
        )
    finally:
        await redis.aclose()
        await engine.dispose()


@celery_app.task(  # type: ignore[untyped-decorator]
    name=ACCEPT_TIMEOUT_TASK,
    ignore_result=True,
    # A lock timeout or dropped connection: the whole transaction rolled back, so retrying is safe.
    autoretry_for=(DBAPIError,),
    retry_backoff=True,
    max_retries=5,
)
def expire_unaccepted_order(order_id: str) -> bool:
    """Queued at ``payment_confirmed`` with a countdown: reject the order if still unaccepted."""
    return asyncio.run(_expire_unaccepted(uuid.UUID(order_id)))


SWEEP_UNACCEPTED_TASK = "orders.sweep_unaccepted"


async def _sweep_unaccepted() -> int:
    settings = get_settings()
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    redis = Redis.from_url(
        settings.redis_url,
        socket_connect_timeout=REDIS_TIMEOUT_SECONDS,
        socket_timeout=REDIS_TIMEOUT_SECONDS,
    )
    try:
        return await service.sweep_unaccepted(
            async_sessionmaker(engine, expire_on_commit=False),
            build_provider(settings, redis),
            datetime.now(UTC),
        )
    finally:
        await redis.aclose()
        await engine.dispose()


@celery_app.task(name=SWEEP_UNACCEPTED_TASK, ignore_result=True)  # type: ignore[untyped-decorator]
def sweep_unaccepted() -> int:
    """Beat, every minute: reject paid orders the merchant left past the accept timeout."""
    return asyncio.run(_sweep_unaccepted())
