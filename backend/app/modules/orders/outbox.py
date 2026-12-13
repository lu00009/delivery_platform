"""Publishes the ``order_events`` outbox to Redis.

The state machine writes an ``order_events`` row in the same transaction as
each status change and calls ``mark_pending``. When that session commits,
``request_relay`` queues the Celery task ``orders.relay_order_events`` at once.
Celery beat also runs it every ``RELAY_INTERVAL_SECONDS``, so an event is
still published if that request is lost.

The relay publishes each unprocessed event's payload (JSON) on the Redis
pub/sub channel ``ORDER_EVENTS_CHANNEL``, oldest first, and sets
``processed_at`` only after the publish succeeded. It stops at the first
failure and leaves that event and the ones after it for the next run, so
events are never skipped or reordered. ``after_publish``, when given, runs
for each event right after its publish (the relay task queues push
notifications with it) and counts as part of the publish: if it raises, the
event stays unprocessed. A Postgres advisory lock lets one
relay run at a time. Delivery is at-least-once: a crash between the publish
and the commit publishes the event again, so subscribers dedupe on
``event_id`` (and can drop a ``version`` older than one already seen).
"""

import asyncio
import json
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

import structlog
from redis.asyncio import Redis
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Session

from app.modules.orders import repository

logger = structlog.get_logger(__name__)

ORDER_EVENTS_CHANNEL = "orders:events"
RELAY_INTERVAL_SECONDS = 2.0
BATCH_SIZE = 100
# Bounds one run; beat starts the next one within RELAY_INTERVAL_SECONDS.
MAX_BATCHES_PER_RUN = 50

_PENDING_KEY = "orders.outbox_pending"


class EventPublisher(Protocol):
    async def publish(self, channel: str, message: str) -> None:
        """Publish or raise."""


AfterPublish = Callable[[Mapping[str, Any]], Awaitable[None]]


class RedisEventPublisher:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def publish(self, channel: str, message: str) -> None:
        await self._redis.publish(channel, message)


# ---------------------------------------------------------------------------
# Relay right after commit


def mark_pending(session: AsyncSession) -> None:
    """Ask for a relay run once ``session`` commits (nothing happens on rollback)."""
    session.info[_PENDING_KEY] = True


def _enqueue_relay() -> None:
    """Queue the relay task. Best effort: beat runs it soon anyway."""
    # Imported here: it loads the Celery app, which only this path needs.
    from app.modules.orders.tasks import relay_order_events

    try:
        relay_order_events.apply_async(retry=False)
    except Exception:
        logger.warning("order_events.enqueue_failed", exc_info=True)


def request_relay() -> None:
    """Queue the relay without blocking the event loop on the broker, if one is running."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        _enqueue_relay()
        return
    loop.run_in_executor(None, _enqueue_relay)


@event.listens_for(Session, "after_commit")
def _relay_after_commit(session: Session) -> None:
    if session.info.pop(_PENDING_KEY, False):
        request_relay()


@event.listens_for(Session, "after_rollback")
def _forget_after_rollback(session: Session) -> None:
    session.info.pop(_PENDING_KEY, None)


# ---------------------------------------------------------------------------
# The relay


@dataclass(frozen=True)
class BatchResult:
    published: int
    # True when the batch was full and published entirely: more may be waiting.
    more: bool


async def relay_batch(
    session: AsyncSession,
    publisher: EventPublisher,
    *,
    after_publish: AfterPublish | None = None,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> BatchResult:
    """Publish up to ``BATCH_SIZE`` events in one transaction; the caller commits.

    Returns no work if another relay holds the lock.
    """
    if not await repository.try_relay_lock(session):
        return BatchResult(published=0, more=False)
    events = await repository.unprocessed_events(session, limit=BATCH_SIZE)
    published = []
    for row in events:
        try:
            await publisher.publish(ORDER_EVENTS_CHANNEL, json.dumps(row.payload))
            if after_publish is not None:
                await after_publish(row.payload)
        except Exception:
            logger.warning("order_events.publish_failed", event_id=str(row.id), exc_info=True)
            break
        published.append(row)
    repository.mark_processed(published, now())
    await repository.save(session)
    return BatchResult(
        published=len(published),
        more=len(events) == BATCH_SIZE and len(published) == len(events),
    )


async def relay_all(
    sessionmaker: async_sessionmaker[AsyncSession],
    publisher: EventPublisher,
    after_publish: AfterPublish | None = None,
) -> int:
    """Publish batches, one committed transaction each, until none is left. Returns the count."""
    total = 0
    for _ in range(MAX_BATCHES_PER_RUN):
        async with sessionmaker() as session:
            result = await relay_batch(session, publisher, after_publish=after_publish)
            await session.commit()
        total += result.published
        if not result.more:
            break
    return total
