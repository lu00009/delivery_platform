"""Celery tasks of the dispatch engine."""

import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from redis.asyncio import Redis
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.redis import REDIS_TIMEOUT_SECONDS
from app.modules.dispatch import service
from app.modules.dispatch.geo import CourierGeo
from app.modules.dispatch.models import JobKind
from app.modules.dispatch.start import ADVANCE_TASK, SWEEP_TASK
from app.worker import celery_app


@asynccontextmanager
async def _resources() -> AsyncIterator[tuple[async_sessionmaker[AsyncSession], CourierGeo]]:
    # Each task run has its own event loop (asyncio.run): no pooled engine or client.
    settings = get_settings()
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    redis = Redis.from_url(
        settings.redis_url,
        socket_connect_timeout=REDIS_TIMEOUT_SECONDS,
        socket_timeout=REDIS_TIMEOUT_SECONDS,
    )
    try:
        yield async_sessionmaker(engine, expire_on_commit=False), CourierGeo(redis)
    finally:
        await redis.aclose()
        await engine.dispose()


async def _advance(job_id: uuid.UUID, kind: JobKind) -> str:
    async with _resources() as (sessionmaker, geo):
        result = await service.DISPATCHER.run_advance(
            sessionmaker, geo, kind, job_id, datetime.now(UTC)
        )
    return result.outcome.value


@celery_app.task(  # type: ignore[untyped-decorator]
    name=ADVANCE_TASK,
    ignore_result=True,
    # The transaction rolled back as a whole (lock timeout, deadlock, dropped connection).
    autoretry_for=(DBAPIError,),
    retry_backoff=True,
    max_retries=5,
)
def advance_dispatch(job_id: str, kind: str = JobKind.ORDER.value) -> str:
    """One engine run for the job: expire a timed-out offer, offer the next courier."""
    return asyncio.run(_advance(uuid.UUID(job_id), JobKind(kind)))


async def _sweep() -> int:
    async with _resources() as (sessionmaker, geo):
        return await service.sweep(sessionmaker, geo)


@celery_app.task(name=SWEEP_TASK, ignore_result=True)  # type: ignore[untyped-decorator]
def sweep_dispatch() -> int:
    """Run the engine for every job still searching for a courier (beat)."""
    return asyncio.run(_sweep())


SWEEP_EXPIRED_OFFERS_TASK = "dispatch.sweep_expired_offers"


async def _sweep_expired_offers() -> int:
    async with _resources() as (sessionmaker, geo):
        return await service.sweep_expired_offers(sessionmaker, geo, datetime.now(UTC))


@celery_app.task(name=SWEEP_EXPIRED_OFFERS_TASK, ignore_result=True)  # type: ignore[untyped-decorator]
def sweep_expired_offers() -> int:
    """Beat, every 30 s: expire offers past their time that are still open; move dispatch on."""
    return asyncio.run(_sweep_expired_offers())
