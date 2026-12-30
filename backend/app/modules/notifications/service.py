"""Push notifications for order events, and the in-app notification list.

The outbox relay queues ``tasks.send_for_event`` for each event that
``rules.plan`` says notifies someone. ``notify_for_event`` then:

1. resolves each planned audience to users (the customer, the merchant's
   staff, the offered courier), renders the text in each user's
   ``preferred_language`` and inserts one ``notifications`` row per user,
   skipping users this event already notified (an event relayed twice);
   commits;
2. pushes each new notification to every device the user registered, with
   no transaction open (FCM can take seconds);
3. sets ``pushed_at`` on the notifications at least one device took, and
   deletes the tokens FCM reported as unregistered; commits.

So an event is pushed at most once per user; a crash between 1 and 2 leaves
the notification in the in-app list without a push. The text is stored as
sent, so the list shows what the user saw even after templates change.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.pagination import Page, PageParams
from app.core.push import PushAdapter, PushMessage, PushOutcome
from app.modules.notifications import repository, rules, templates
from app.modules.notifications.models import Notification, NotificationKind
from app.modules.notifications.schemas import NotificationOut
from app.modules.orders import accept_timeout
from app.modules.users.models import User

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class NotifyResult:
    notified: int = 0
    pushes_sent: int = 0
    tokens_removed: int = 0


@dataclass(frozen=True)
class _Outgoing:
    notification_id: uuid.UUID
    tokens: list[str]
    text: templates.Text
    data: dict[str, str]
    planned: rules.Planned


def _uuid(value: object) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value)) if value else None
    except ValueError:
        return None


async def _recipients(
    session: AsyncSession, audience: rules.Audience, payload: Mapping[str, Any]
) -> list[User]:
    user_ids: list[uuid.UUID] = []
    match audience:
        case rules.Audience.CUSTOMER:
            customer_id = _uuid(payload.get("customer_id"))
            user_ids = [customer_id] if customer_id else []
        case rules.Audience.MERCHANT_STAFF:
            merchant_id = _uuid(payload.get("merchant_id"))
            user_ids = await repository.staff_user_ids(session, merchant_id) if merchant_id else []
        case rules.Audience.OFFERED_COURIER:
            courier_id = _uuid((payload.get("meta") or {}).get("offered_courier_id"))
            user_id = await repository.courier_user_id(session, courier_id) if courier_id else None
            user_ids = [user_id] if user_id else []
        case rules.Audience.PREVIOUS_COURIER:
            previous = _uuid((payload.get("meta") or {}).get("previous_courier_id"))
            if previous is not None and previous != _uuid(payload.get("courier_id")):
                user_id = await repository.courier_user_id(session, previous)
                user_ids = [user_id] if user_id else []
    return await repository.users_by_ids(session, user_ids)


def _push_data(
    kind: NotificationKind, payload: Mapping[str, Any], accept_deadline_at: str = ""
) -> dict[str, str]:
    """String values only: FCM data payloads are string to string."""
    data = {
        "type": kind.value,
        "event_id": str(payload["event_id"]),
        "order_id": str(payload.get("order_id") or ""),
        "short_code": str(payload.get("short_code") or ""),
    }
    if payload.get("parcel_id"):
        data["parcel_id"] = str(payload["parcel_id"])
    if kind in (NotificationKind.NEW_OFFER, NotificationKind.PARCEL_NEW_OFFER):
        meta = payload.get("meta") or {}
        data["offer_id"] = str(meta.get("offer_id") or "")
        data["expires_at"] = str(meta.get("expires_at") or "")
    if kind == NotificationKind.NEW_ORDER:
        # The merchant app stops ringing then, even if it never opens.
        data["accept_deadline_at"] = accept_deadline_at
    return data


async def _accept_deadline_at(session: AsyncSession, payload: Mapping[str, Any]) -> str:
    """ISO time the accept timeout rejects the order: confirmation plus the timeout in force."""
    try:
        confirmed_at = datetime.fromisoformat(str(payload["occurred_at"]))
    except (KeyError, ValueError):
        return ""
    timeout_sec = await accept_timeout.timeout_seconds(session)
    return (confirmed_at + timedelta(seconds=timeout_sec)).isoformat()


def _amount_santim(payload: Mapping[str, Any]) -> int:
    amount = (payload.get("meta") or {}).get("amount_santim")
    return amount if isinstance(amount, int) else 0


async def _record(
    session: AsyncSession, payload: Mapping[str, Any], planned: list[rules.Planned]
) -> list[_Outgoing]:
    event_id = uuid.UUID(str(payload["event_id"]))
    order_id = _uuid(payload.get("order_id"))
    code = str(payload.get("short_code") or "")
    outgoing: list[_Outgoing] = []
    deadline = (
        await _accept_deadline_at(session, payload)
        if any(item.kind == NotificationKind.NEW_ORDER for item in planned)
        else ""
    )
    for item in planned:
        data = _push_data(item.kind, payload, deadline)
        for user in await _recipients(session, item.audience, payload):
            text = templates.render(
                item.kind,
                user.preferred_language,
                code=code,
                amount_santim=_amount_santim(payload),
            )
            notification_id = await repository.insert_if_new(
                session,
                user_id=user.id,
                event_id=event_id,
                order_id=order_id,
                kind=item.kind.value,
                title=text.title,
                body=text.body,
                data=data,
                language=user.preferred_language,
            )
            if notification_id is None:
                continue
            tokens = await repository.device_tokens(session, user.id)
            outgoing.append(_Outgoing(notification_id, tokens, text, data, item))
    return outgoing


async def notify_for_event(
    sessionmaker: async_sessionmaker[AsyncSession],
    adapter: PushAdapter,
    payload: Mapping[str, Any],
    now: datetime,
) -> NotifyResult:
    """Record and push the notifications for one ``order_events`` payload."""
    planned = rules.plan(payload)
    if not planned:
        return NotifyResult()

    async with sessionmaker() as session:
        outgoing = await _record(session, payload, planned)
        await session.commit()

    sent, removed = await _push(sessionmaker, adapter, outgoing, now)
    logger.info(
        "notifications.sent",
        event_id=str(payload["event_id"]),
        notified=len(outgoing),
        pushes_sent=sent,
        tokens_removed=removed,
    )
    return NotifyResult(notified=len(outgoing), pushes_sent=sent, tokens_removed=removed)


async def _push(
    sessionmaker: async_sessionmaker[AsyncSession],
    adapter: PushAdapter,
    outgoing: list[_Outgoing],
    now: datetime,
) -> tuple[int, int]:
    """Push each notification to its devices, then record the outcome. (sent, tokens removed)"""
    pushed: list[uuid.UUID] = []
    dead: set[str] = set()
    sent = 0
    for item in outgoing:
        delivered = False
        for token in item.tokens:
            outcome = await adapter.send(
                PushMessage(
                    token=token,
                    title=item.text.title,
                    body=item.text.body,
                    data=item.data,
                    high_priority=item.planned.high_priority,
                    data_only=item.planned.data_only,
                    android_alarm=item.planned.android_alarm,
                )
            )
            if outcome == PushOutcome.SENT:
                delivered = True
                sent += 1
            elif outcome == PushOutcome.UNREGISTERED:
                dead.add(token)
        if delivered:
            pushed.append(item.notification_id)

    if pushed or dead:
        async with sessionmaker() as session:
            await repository.mark_pushed(session, pushed, now)
            await repository.delete_tokens(session, dead)
            await session.commit()
    return sent, len(dead)


@dataclass(frozen=True)
class UserMessage:
    """What a user was told, for the caller to send by SMS as well."""

    text: templates.Text
    phone: str | None


async def notify_user(
    sessionmaker: async_sessionmaker[AsyncSession],
    adapter: PushAdapter,
    now: datetime,
    *,
    user_id: uuid.UUID,
    kind: NotificationKind,
    event_id: uuid.UUID,
    code: str,
    amount_santim: int,
    extra_data: Mapping[str, str],
) -> UserMessage | None:
    """Notify one user of something that is not an order event; pushed once per event.

    Returns the text also when the event was already pushed (a retried task),
    or None when the user no longer exists.
    """
    async with sessionmaker() as session:
        users = await repository.users_by_ids(session, [user_id])
        if not users:
            return None
        [user] = users
        text = templates.render(
            kind, user.preferred_language, code=code, amount_santim=amount_santim
        )
        data = {"type": kind.value, "event_id": str(event_id), **extra_data}
        notification_id = await repository.insert_if_new(
            session,
            user_id=user.id,
            event_id=event_id,
            order_id=None,
            kind=kind.value,
            title=text.title,
            body=text.body,
            data=data,
            language=user.preferred_language,
        )
        outgoing = []
        if notification_id is not None:
            tokens = await repository.device_tokens(session, user.id)
            planned = rules.Planned(kind, rules.Audience.CUSTOMER)
            outgoing.append(_Outgoing(notification_id, tokens, text, data, planned))
        message = UserMessage(text=text, phone=user.phone)
        await session.commit()
    await _push(sessionmaker, adapter, outgoing, now)
    return message


# ---------------------------------------------------------------------------
# In-app list


def _notification_out(notification: Notification) -> NotificationOut:
    return NotificationOut(
        id=notification.id,
        kind=NotificationKind(notification.kind),
        title=notification.title,
        body=notification.body,
        language=notification.language,
        order_id=notification.order_id,
        data={str(k): str(v) for k, v in notification.data.items()},
        pushed=notification.pushed_at is not None,
        created_at=notification.created_at,
    )


async def list_mine(session: AsyncSession, user: User, page: PageParams) -> Page[NotificationOut]:
    rows = await repository.list_for_user(
        session, user.id, limit=page.fetch_limit, offset=page.offset
    )
    return page.build([_notification_out(row) for row in rows])
