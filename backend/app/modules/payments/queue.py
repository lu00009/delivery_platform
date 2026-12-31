"""Queue payment Celery tasks once the current transaction commits.

A task queued before the commit could run before its rows are visible, so
``after_commit`` collects the requests in ``session.info`` and sends them
when the session commits (nothing is sent on rollback). Sending is best
effort: the reconciliation job picks up whatever a lost task missed.

``countdown`` (seconds) delays the task, e.g. the merchant accept timeout.
"""

import asyncio
from typing import Any

import structlog
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

logger = structlog.get_logger(__name__)

_KEY = "payments.queued_tasks"

PROCESS_WEBHOOK_TASK = "payments.process_webhook_event"
RECONCILE_TASK = "payments.reconcile"
VERIFY_PAYMENT_TASK = "payments.verify_payment"
SEND_REFUND_TASK = "payments.send_refund"
TRACK_REFUNDS_TASK = "payments.track_refunds"
# The payouts module's tasks (payouts.transfers).
CHECK_PAYOUT_TASK = "payouts.check_transfer"
RUN_TRANSFERS_TASK = "payouts.run_transfers"


def after_commit(
    session: AsyncSession, task_name: str, *args: Any, countdown: float | None = None
) -> None:
    session.info.setdefault(_KEY, []).append((task_name, args, countdown))


def _send_now(task_name: str, args: tuple[Any, ...], countdown: float | None) -> None:
    # Imported here: only this path needs the Celery app.
    from app.worker import celery_app

    try:
        celery_app.send_task(task_name, args=list(args), countdown=countdown, retry=False)
    except Exception:
        logger.warning("payments.enqueue_failed", task=task_name, exc_info=True)


def send(task_name: str, args: tuple[Any, ...], countdown: float | None = None) -> None:
    """Send without blocking the event loop on the broker, if one is running."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        _send_now(task_name, args, countdown)
        return
    loop.run_in_executor(None, _send_now, task_name, args, countdown)


@event.listens_for(Session, "after_commit")
def _send_after_commit(session: Session) -> None:
    for task_name, args, countdown in session.info.pop(_KEY, []):
        send(task_name, args, countdown)


@event.listens_for(Session, "after_rollback")
def _forget_after_rollback(session: Session) -> None:
    session.info.pop(_KEY, None)
