"""Queue the push task for a relayed order event (called by the outbox relay).

Only events that notify someone (``rules.plan``) are queued. Raises if the
broker refuses the task, so the relay leaves the event unprocessed and tries
again; the task skips users the event already notified, so a second queueing
pushes nothing twice.
"""

import asyncio
from collections.abc import Mapping
from typing import Any, Final

from app.modules.notifications import rules

SEND_FOR_EVENT_TASK: Final = "notifications.send_for_event"


def _send(payload: dict[str, Any]) -> None:
    # Imported here: only this path needs the Celery app.
    from app.worker import celery_app

    celery_app.send_task(SEND_FOR_EVENT_TASK, args=[payload], retry=False)


async def enqueue_for_event(payload: Mapping[str, Any]) -> None:
    if not rules.plan(payload):
        return
    await asyncio.to_thread(_send, dict(payload))
