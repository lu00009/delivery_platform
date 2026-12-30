"""Celery tasks of the payouts module."""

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
from app.core.errors import ExternalServiceError
from app.core.push import build_push_adapter, close_push_adapter
from app.core.redis import REDIS_TIMEOUT_SECONDS
from app.core.sms import get_sms_adapter
from app.modules.notifications.models import NotificationKind
from app.modules.payments import queue
from app.modules.payouts import notify as payout_notify
from app.modules.payouts import transfers, withdrawals
from app.modules.payouts.providers import PayoutProvider, build_payout_provider
from app.worker import celery_app

WEEKLY_TASK = "payouts.run_weekly"


async def _run_weekly() -> int:
    # Each task run has its own event loop (asyncio.run): no pooled engine or client.
    settings = get_settings()
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    try:
        report = await withdrawals.run_weekly(
            async_sessionmaker(engine, expire_on_commit=False),
            build_payout_provider(settings),
            datetime.now(UTC),
            settings.settlement_hold_days,
        )
    finally:
        await engine.dispose()
    return report.paid_out


@celery_app.task(  # type: ignore[untyped-decorator]
    name=WEEKLY_TASK,
    ignore_result=True,
    # Safe to retry: whoever is in this Monday's batch is skipped.
    autoretry_for=(DBAPIError,),
    retry_backoff=True,
    max_retries=5,
)
def run_weekly() -> int:
    """Beat, Mondays 09:00 in Adama: pay the available balances out."""
    paid_out = asyncio.run(_run_weekly())
    # An automatic provider sends them now rather than at the next tick.
    queue.send(queue.RUN_TRANSFERS_TASK, ())
    return paid_out


@asynccontextmanager
async def _transfers_runtime() -> AsyncIterator[
    tuple[async_sessionmaker[AsyncSession], Redis, PayoutProvider]
]:
    settings = get_settings()
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    redis = Redis.from_url(
        settings.redis_url,
        socket_connect_timeout=REDIS_TIMEOUT_SECONDS,
        socket_timeout=REDIS_TIMEOUT_SECONDS,
    )
    try:
        yield (
            async_sessionmaker(engine, expire_on_commit=False),
            redis,
            build_payout_provider(settings),
        )
    finally:
        await redis.aclose()
        await engine.dispose()


async def _run_transfers() -> int:
    async with _transfers_runtime() as (sessionmaker, redis, provider):
        return await transfers.run(sessionmaker, redis, provider, datetime.now(UTC))


@celery_app.task(name=queue.RUN_TRANSFERS_TASK, ignore_result=True)  # type: ignore[untyped-decorator]
def run_transfers() -> int:
    """Beat, every 5 min: send requested payouts and follow those under way.

    Does nothing with the ``manual`` provider.
    """
    return asyncio.run(_run_transfers())


async def _check_transfer(reference: str) -> None:
    async with _transfers_runtime() as (sessionmaker, _, provider):
        await transfers.check(sessionmaker, provider, reference, datetime.now(UTC))


@celery_app.task(  # type: ignore[untyped-decorator]
    name=queue.CHECK_PAYOUT_TASK,
    ignore_result=True,
    autoretry_for=(ExternalServiceError, DBAPIError),
    retry_backoff=True,
    max_retries=5,
)
def check_transfer(reference: str) -> None:
    """After a payout webhook: ask the provider about that payout."""
    asyncio.run(_check_transfer(reference))


async def _notify(
    kind: str, event_id: str, user_id: str, amount_santim: int, detail: str, payout_id: str
) -> bool:
    settings = get_settings()
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    redis = Redis.from_url(
        settings.redis_url,
        socket_connect_timeout=REDIS_TIMEOUT_SECONDS,
        socket_timeout=REDIS_TIMEOUT_SECONDS,
    )
    push = build_push_adapter(settings)
    try:
        return await payout_notify.send(
            async_sessionmaker(engine, expire_on_commit=False),
            redis,
            push,
            get_sms_adapter(settings),
            datetime.now(UTC),
            kind=NotificationKind(kind),
            event_id=uuid.UUID(event_id),
            user_id=uuid.UUID(user_id),
            amount_santim=amount_santim,
            detail=detail,
            payout_id=payout_id,
        )
    finally:
        await close_push_adapter(push)
        await redis.aclose()
        await engine.dispose()


@celery_app.task(  # type: ignore[untyped-decorator]
    name=payout_notify.NOTIFY_TASK,
    ignore_result=True,
    # Safe to retry: an event already sent is not sent again.
    autoretry_for=(DBAPIError,),
    retry_backoff=True,
    max_retries=5,
)
def notify(
    kind: str, event_id: str, user_id: str, amount_santim: int, detail: str, payout_id: str
) -> bool:
    """Push and text a courier or merchant owner about a payout or their payout account."""
    return asyncio.run(_notify(kind, event_id, user_id, amount_santim, detail, payout_id))
