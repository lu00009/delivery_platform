"""Relays the ``parcel_events`` outbox to notifications.

The state machine writes a ``parcel_events`` row in the same transaction as
each change and calls ``mark_pending``; when that session commits the relay
task (``parcels.relay_events``) is queued, and Celery beat runs it every
``RELAY_INTERVAL_SECONDS`` too. For each unprocessed event, oldest first, the
relay calls ``handle`` (``notify.enqueue_for_event``: queues the push and
SMS tasks the event needs) and sets ``processed_at`` once that succeeded. It
stops at the first failure, so events are never skipped or reordered. Rows
are locked with ``SKIP LOCKED``, so two relays never handle the same event.
At least once: the tasks dedupe on ``event_id``.
"""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime
from typing import Any, Final

import structlog
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Session

logger = structlog.get_logger(__name__)

RELAY_TASK: Final = "parcels.relay_events"
RELAY_INTERVAL_SECONDS: Final = 2.0
BATCH_SIZE: Final = 100
MAX_BATCHES_PER_RUN: Final = 50
_PENDING_KEY: Final = "parcels.outbox_pending"

Handler = Callable[[Mapping[str, Any]], Awaitable[None]]


def mark_pending(session: AsyncSession) -> None:
    """Ask for a relay run once ``session`` commits (nothing happens on rollback)."""
    session.info[_PENDING_KEY] = True


def _enqueue_relay() -> None:
    # Imported here: only this path needs the Celery app.
    from app.worker import celery_app

    try:
        celery_app.send_task(RELAY_TASK, retry=False)
    except Exception:
        logger.warning("parcel_events.enqueue_failed", exc_info=True)


def request_relay() -> None:
    """Queue the relay without blocking the event loop on the broker. Best effort: beat runs it."""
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


async def relay_batch(
    session: AsyncSession,
    handle: Handler,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> tuple[int, bool]:
    """Handle up to ``BATCH_SIZE`` events; the caller commits. Returns (handled, more waiting)."""
    # Imported here: the repository imports the models, which import this module's users.
    from app.modules.parcels import repository

    events = await repository.lock_unprocessed_events(session, BATCH_SIZE)
    handled = 0
    for row in events:
        try:
            await handle(row.payload)
        except Exception:
            logger.warning("parcel_events.handle_failed", event_id=str(row.id), exc_info=True)
            break
        row.processed_at = now()
        handled += 1
    await session.flush()
    return handled, len(events) == BATCH_SIZE and handled == len(events)


async def relay_all(sessionmaker: async_sessionmaker[AsyncSession], handle: Handler) -> int:
    """Handle batches, one committed transaction each, until none is left. Returns the count."""
    total = 0
    for _ in range(MAX_BATCHES_PER_RUN):
        async with sessionmaker() as session:
            handled, more = await relay_batch(session, handle)
            await session.commit()
        total += handled
        if not more:
            break
    return total
