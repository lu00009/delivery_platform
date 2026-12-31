"""Celery tasks of the payments module."""

import asyncio
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.redis import REDIS_TIMEOUT_SECONDS
from app.modules.payments import queue, service
from app.modules.payments.errors import PaymentProviderError
from app.modules.payments.providers import PaymentProvider, build_provider
from app.worker import celery_app

Runtime = tuple[async_sessionmaker[AsyncSession], PaymentProvider]


@asynccontextmanager
async def _runtime() -> AsyncIterator[Runtime]:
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
        yield async_sessionmaker(engine, expire_on_commit=False), build_provider(settings, redis)
    finally:
        await redis.aclose()
        await engine.dispose()


def _run[T](work: Callable[[async_sessionmaker[AsyncSession], PaymentProvider], Awaitable[T]]) -> T:
    async def main() -> T:
        async with _runtime() as (sessionmaker, provider):
            return await work(sessionmaker, provider)

    return asyncio.run(main())


@celery_app.task(  # type: ignore[untyped-decorator]
    name=queue.PROCESS_WEBHOOK_TASK,
    ignore_result=True,
    autoretry_for=(PaymentProviderError,),
    retry_backoff=True,
    max_retries=5,
)
def process_webhook_event(event_id: str) -> None:
    """Verify a webhook's transaction with the provider and apply it (idempotent)."""
    _run(
        lambda sm, provider: service.process_webhook_event(
            sm, provider, uuid.UUID(event_id), datetime.now(UTC)
        )
    )


@celery_app.task(name=queue.RECONCILE_TASK, ignore_result=True)  # type: ignore[untyped-decorator]
def reconcile() -> None:
    """Beat, every 2 min: re-verify open payments, expire those past the timeout."""
    _run(lambda sm, provider: service.reconcile(sm, provider, datetime.now(UTC)))


@celery_app.task(name=queue.VERIFY_PAYMENT_TASK, ignore_result=True)  # type: ignore[untyped-decorator]
def verify_payment(payment_id: str) -> None:
    """Ask the provider about a payment its customer is waiting for. Their next poll asks again."""
    _run(
        lambda sm, provider: service.check_waiting_payment(
            sm, provider, uuid.UUID(payment_id), datetime.now(UTC)
        )
    )


@celery_app.task(name=queue.SEND_REFUND_TASK, ignore_result=True)  # type: ignore[untyped-decorator]
def send_refund(refund_id: str) -> None:
    """Ask the provider for one refund. Not retried here: the provider adapter does it."""
    _run(
        lambda sm, provider: service.send_refund(
            sm, provider, uuid.UUID(refund_id), datetime.now(UTC)
        )
    )


@celery_app.task(name=queue.TRACK_REFUNDS_TASK, ignore_result=True)  # type: ignore[untyped-decorator]
def track_refunds() -> None:
    """Beat, every 10 min: send refunds whose task was lost, poll those under way."""
    _run(lambda sm, provider: service.track_refunds(sm, provider, datetime.now(UTC)))


SWEEP_UNPAID_ORDERS_TASK = "payments.sweep_unpaid_orders"
RECHECK_CLOSED_TASK = "payments.recheck_closed_payments"


@celery_app.task(name=SWEEP_UNPAID_ORDERS_TASK, ignore_result=True)  # type: ignore[untyped-decorator]
def sweep_unpaid_orders() -> int:
    """Beat, every 2 min: cancel ``pending_payment`` orders older than 30 min, stock restored."""
    return _run(lambda sm, provider: service.sweep_unpaid_orders(sm, provider, datetime.now(UTC)))


@celery_app.task(name=RECHECK_CLOSED_TASK, ignore_result=True)  # type: ignore[untyped-decorator]
def recheck_closed_payments() -> int:
    """Beat, every 10 min: re-verify payments closed by timeout in the last 24 h."""
    return _run(
        lambda sm, provider: service.recheck_closed_payments(sm, provider, datetime.now(UTC))
    )
