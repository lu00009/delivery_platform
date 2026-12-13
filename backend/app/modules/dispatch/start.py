"""Starting the courier search when the merchant accepts an order.

``state_machine.transition`` calls ``mark_searching`` before it writes a move
to ``accepted`` (so ``dispatch_status`` changes in the same UPDATE) and
``start`` after it. ``start`` creates the order's ``dispatch_jobs`` row (or
resets it) and queues ``ADVANCE_TASK`` once the transaction commits, which
runs the first round at once. The beat sweep (``SWEEP_TASK``) catches up on
any send that was lost.

This module must not import the state machine: the state machine imports it.
"""

import uuid
from datetime import datetime
from typing import Final

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.dispatch import repository
from app.modules.orders.models import DispatchStatus, Order
from app.modules.payments import queue

ADVANCE_TASK: Final = "dispatch.advance"
SWEEP_TASK: Final = "dispatch.sweep"


def mark_searching(order: Order) -> None:
    order.dispatch_status = DispatchStatus.SEARCHING


async def start(session: AsyncSession, order_id: uuid.UUID, now: datetime) -> None:
    """(Re)start the search for ``order_id`` and run its first round once ``session`` commits."""
    await repository.reset_job(session, order_id, now)
    queue_advance(session, order_id)


def queue_advance(
    session: AsyncSession, order_id: uuid.UUID, countdown: float | None = None
) -> None:
    """Run the engine for ``order_id`` after the commit (and ``countdown`` seconds)."""
    queue.after_commit(session, ADVANCE_TASK, str(order_id), countdown=countdown)
