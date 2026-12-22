"""Celery tasks of the parcels module: the outbox relay and the parcel SMS."""

import asyncio
from typing import Any

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.redis import REDIS_TIMEOUT_SECONDS
from app.core.sms import get_sms_adapter
from app.modules.parcels import notify, outbox
from app.worker import celery_app


async def _relay() -> int:
    # Each task run has its own event loop (asyncio.run): no pooled engine.
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        return await outbox.relay_all(
            async_sessionmaker(engine, expire_on_commit=False), notify.enqueue_for_event
        )
    finally:
        await engine.dispose()


@celery_app.task(name=outbox.RELAY_TASK, ignore_result=True)  # type: ignore[untyped-decorator]
def relay_parcel_events() -> int:
    """Hand unprocessed parcel events to the push and SMS tasks (after commit and beat)."""
    return asyncio.run(_relay())


async def _send_sms(payload: dict[str, Any]) -> bool:
    settings = get_settings()
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    redis = Redis.from_url(
        settings.redis_url,
        socket_connect_timeout=REDIS_TIMEOUT_SECONDS,
        socket_timeout=REDIS_TIMEOUT_SECONDS,
    )
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            return await notify.send_sms_for_event(
                session, redis, get_sms_adapter(settings), settings, payload
            )
    finally:
        await redis.aclose()
        await engine.dispose()


# Never retried: an SMS is not idempotent (and the event's key makes it at most once).
@celery_app.task(name=notify.SEND_SMS_TASK, ignore_result=True)  # type: ignore[untyped-decorator]
def send_parcel_sms(payload: dict[str, Any]) -> bool:
    return asyncio.run(_send_sms(payload))
