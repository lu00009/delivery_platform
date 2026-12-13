"""Celery tasks of the notifications module."""

import asyncio
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.push import build_push_adapter, close_push_adapter
from app.modules.notifications import service
from app.modules.notifications.enqueue import SEND_FOR_EVENT_TASK
from app.worker import celery_app


async def _send_for_event(payload: dict[str, Any]) -> int:
    # Each task run has its own event loop (asyncio.run): no pooled engine or client.
    settings = get_settings()
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    adapter = build_push_adapter(settings)
    try:
        result = await service.notify_for_event(
            async_sessionmaker(engine, expire_on_commit=False),
            adapter,
            payload,
            datetime.now(UTC),
        )
    finally:
        await close_push_adapter(adapter)
        await engine.dispose()
    return result.notified


@celery_app.task(  # type: ignore[untyped-decorator]
    name=SEND_FOR_EVENT_TASK,
    ignore_result=True,
    # Safe to retry: users the event already notified are skipped, so nobody
    # is pushed twice. Pushes themselves are never retried.
    autoretry_for=(DBAPIError,),
    retry_backoff=True,
    max_retries=5,
)
def send_for_event(payload: dict[str, Any]) -> int:
    """Record and push the notifications for one relayed ``order_events`` payload."""
    return asyncio.run(_send_for_event(payload))
