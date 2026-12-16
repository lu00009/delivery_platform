"""Celery tasks of the idempotency module."""

import asyncio
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.modules.idempotency import service
from app.worker import celery_app

PURGE_EXPIRED_TASK = "idempotency.purge_expired"


async def _purge() -> int:
    # Each task run has its own event loop (asyncio.run): no pooled engine.
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        return await service.purge_expired(
            async_sessionmaker(engine, expire_on_commit=False), datetime.now(UTC)
        )
    finally:
        await engine.dispose()


@celery_app.task(name=PURGE_EXPIRED_TASK, ignore_result=True)  # type: ignore[untyped-decorator]
def purge_expired() -> int:
    """Beat, daily: delete expired idempotency keys in batches."""
    return asyncio.run(_purge())
