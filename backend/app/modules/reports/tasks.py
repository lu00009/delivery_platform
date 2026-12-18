"""Celery tasks of the reports module."""

import asyncio
import uuid
from datetime import UTC, datetime

from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.storage import get_storage
from app.modules.reports import service
from app.worker import celery_app


async def _generate(export_id: uuid.UUID) -> bool:
    # Each run has its own event loop (asyncio.run): no pooled engine.
    settings = get_settings()
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            done = await service.generate_queued(
                session, get_storage(settings), export_id, datetime.now(UTC)
            )
            await session.commit()
            return done
    finally:
        await engine.dispose()


@celery_app.task(  # type: ignore[untyped-decorator]
    name=service.GENERATE_EXPORT_TASK,
    ignore_result=True,
    # The transaction rolled back whole and the upload overwrites: retrying is safe.
    autoretry_for=(DBAPIError,),
    retry_backoff=True,
    max_retries=3,
)
def generate_export(export_id: str) -> bool:
    """Generate a long-range CSV export queued by ``POST /admin/reports/exports``."""
    return asyncio.run(_generate(uuid.UUID(export_id)))
