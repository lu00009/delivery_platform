"""The merchant accept timeout, scheduled when an order becomes ``payment_confirmed``.

``state_machine.transition`` calls ``schedule`` for every move to
``payment_confirmed``. Once that transaction commits, the Celery task
``ACCEPT_TIMEOUT_TASK`` is queued with a countdown of
``merchant_accept_timeout_sec`` from the platform settings in force. The task
runs ``service.expire_unaccepted``: it locks the order and rejects it with
``MERCHANT_TIMEOUT`` (and a refund) only if it is still ``payment_confirmed``,
so a merchant who accepted a moment earlier wins.

Queueing is best effort, like every after-commit task: a lost send leaves the
order waiting for the merchant.
"""

import uuid
from typing import Final

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.payments import queue
from app.modules.platform_settings import repository as settings_repository
from app.modules.platform_settings.models import DEFAULT_VALUES

logger = structlog.get_logger(__name__)

ACCEPT_TIMEOUT_TASK: Final = "orders.expire_unaccepted_order"
_DEFAULT_TIMEOUT_SEC: Final = int(str(DEFAULT_VALUES["merchant_accept_timeout_sec"]))


async def timeout_seconds(session: AsyncSession) -> int:
    """``merchant_accept_timeout_sec`` in force; the default if no settings row exists."""
    row = await settings_repository.get_latest(session)
    if row is None:
        logger.warning("orders.accept_timeout_default_used")
        return _DEFAULT_TIMEOUT_SEC
    return row.merchant_accept_timeout_sec


async def schedule(session: AsyncSession, order_id: uuid.UUID) -> None:
    """Queue the timeout check for ``order_id`` once ``session`` commits."""
    delay = await timeout_seconds(session)
    queue.after_commit(session, ACCEPT_TIMEOUT_TASK, str(order_id), countdown=delay)
