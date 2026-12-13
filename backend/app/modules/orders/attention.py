"""Flagging an order ``needs_attention`` for an admin.

Dispatch flags an order it found no courier for in 15 minutes, the delivery
module one with a reported issue or a locked delivery code. Flagging never
changes the order's status. The reason is the latest one; ``needs_attention_at``
stays the time it was first flagged, so the admin queue keeps its order.
Only an admin clears the flag (reassigning the courier does).
"""

from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.orders import event_types, repository, state_machine
from app.modules.orders.models import Order

EVENT_NEEDS_ATTENTION = event_types.NEEDS_ATTENTION


def set_flag(order: Order, reason: str, now: datetime) -> None:
    """Set the flag on the (locked) order object without writing it."""
    if not order.needs_attention:
        order.needs_attention_at = now
    order.needs_attention = True
    order.needs_attention_reason = reason


def clear_flag(order: Order) -> None:
    order.needs_attention = False
    order.needs_attention_reason = None
    order.needs_attention_at = None


async def flag(
    session: AsyncSession,
    order: Order,
    reason: str,
    actor: state_machine.Actor,
    now: datetime,
    meta: dict[str, Any] | None = None,
) -> None:
    """Flag the locked order, write it, and publish ``order.needs_attention``.

    Call it once per transaction, with no other change to the order pending
    after it: each extra UPDATE of an order makes Postgres re-check its foreign
    keys (see ``state_machine.transition``).
    """
    set_flag(order, reason, now)
    await repository.save(session)
    await state_machine.record_event(
        session, order, EVENT_NEEDS_ATTENTION, actor, {"reason": reason, **(meta or {})}
    )
