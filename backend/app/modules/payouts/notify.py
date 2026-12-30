"""Pushes and SMS about payouts and the payout account.

Each message goes to the courier or the merchant's owner as a push (kept in
the in-app list) and, with the same text, as an SMS. The task runs after the
commit. An event notifies once: the notification row is unique per event and
user, and the SMS is claimed in Redis before it is sent (a lost SMS is better
than a doubled one: the app shows the payout's status anyway).
"""

import uuid
from datetime import datetime
from typing import Final

import structlog
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.phone import mask_phone
from app.core.push import PushAdapter
from app.core.sms import SmsAdapter
from app.modules.notifications import service as notifications
from app.modules.notifications.models import NotificationKind
from app.modules.payments import queue
from app.modules.payouts.models import Payout

logger = structlog.get_logger(__name__)

NOTIFY_TASK: Final = "payouts.notify"
SMS_ONCE_TTL_SECONDS: Final = 7 * 24 * 60 * 60


def _queue(
    session: AsyncSession,
    kind: NotificationKind,
    event_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    amount_santim: int = 0,
    detail: str = "",
    payout_id: uuid.UUID | None = None,
) -> None:
    queue.after_commit(
        session,
        NOTIFY_TASK,
        kind.value,
        str(event_id),
        str(user_id),
        amount_santim,
        detail,
        str(payout_id) if payout_id else "",
    )


def paid(session: AsyncSession, payout: Payout, event_id: uuid.UUID, user_id: uuid.UUID) -> None:
    _queue(
        session,
        NotificationKind.PAYOUT_PAID,
        event_id,
        user_id,
        amount_santim=payout.amount_santim - payout.fee_santim,
        detail=payout.reference or "",
        payout_id=payout.id,
    )


def failed(session: AsyncSession, payout: Payout, event_id: uuid.UUID, user_id: uuid.UUID) -> None:
    _queue(
        session,
        NotificationKind.PAYOUT_FAILED,
        event_id,
        user_id,
        amount_santim=payout.amount_santim,
        payout_id=payout.id,
    )


def account_needed(session: AsyncSession, event_id: uuid.UUID, user_id: uuid.UUID) -> None:
    """The weekly payout skipped them: no payout account, or its name is not verified."""
    _queue(session, NotificationKind.PAYOUT_ACCOUNT_NEEDED, event_id, user_id)


def account_changed(
    session: AsyncSession, *, event_id: uuid.UUID, user_id: uuid.UUID, sent_to: str
) -> None:
    """``sent_to`` is the new account with its number masked."""
    _queue(session, NotificationKind.PAYOUT_ACCOUNT_CHANGED, event_id, user_id, detail=sent_to)


async def send(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    push: PushAdapter,
    sms: SmsAdapter,
    now: datetime,
    *,
    kind: NotificationKind,
    event_id: uuid.UUID,
    user_id: uuid.UUID,
    amount_santim: int,
    detail: str,
    payout_id: str,
) -> bool:
    """Push and text the user, once per event. True if an SMS was sent now."""
    message = await notifications.notify_user(
        sessionmaker,
        push,
        now,
        user_id=user_id,
        kind=kind,
        event_id=event_id,
        code=detail,
        amount_santim=amount_santim,
        extra_data={"payout_id": payout_id} if payout_id else {},
    )
    if message is None or message.phone is None:
        return False
    if not await redis.set(f"payouts:sms:{event_id}", "1", nx=True, ex=SMS_ONCE_TTL_SECONDS):
        return False
    await sms.send_sms(message.phone, message.text.body)
    logger.info("payout.sms_sent", kind=kind.value, phone=mask_phone(message.phone))
    return True
