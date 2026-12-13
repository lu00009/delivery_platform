import uuid
from collections.abc import Collection
from datetime import datetime
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.ids import uuid7
from app.modules.couriers.models import Courier
from app.modules.devices.models import Device
from app.modules.merchants.models import MerchantStaff
from app.modules.notifications.models import Notification
from app.modules.users.models import Language, User


async def users_by_ids(session: AsyncSession, user_ids: Collection[uuid.UUID]) -> list[User]:
    if not user_ids:
        return []
    result = await session.scalars(select(User).where(User.id.in_(user_ids)).order_by(User.id))
    return list(result)


async def staff_user_ids(session: AsyncSession, merchant_id: uuid.UUID) -> list[uuid.UUID]:
    """Everyone on the merchant's staff, the owner included."""
    result = await session.scalars(
        select(MerchantStaff.user_id).where(MerchantStaff.merchant_id == merchant_id)
    )
    return list(result)


async def courier_user_id(session: AsyncSession, courier_id: uuid.UUID) -> uuid.UUID | None:
    user_id: uuid.UUID | None = await session.scalar(
        select(Courier.user_id).where(Courier.id == courier_id)
    )
    return user_id


async def insert_if_new(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    event_id: uuid.UUID,
    order_id: uuid.UUID | None,
    kind: str,
    title: str,
    body: str,
    data: dict[str, Any],
    language: Language,
) -> uuid.UUID | None:
    """Insert the notification; None if this event already notified this user."""
    statement = (
        insert(Notification)
        .values(
            id=uuid7(),
            user_id=user_id,
            event_id=event_id,
            order_id=order_id,
            kind=kind,
            title=title,
            body=body,
            data=data,
            language=language,
        )
        .on_conflict_do_nothing(index_elements=[Notification.event_id, Notification.user_id])
        .returning(Notification.id)
    )
    notification_id: uuid.UUID | None = await session.scalar(statement)
    return notification_id


async def device_tokens(session: AsyncSession, user_id: uuid.UUID) -> list[str]:
    result = await session.scalars(
        select(Device.fcm_token).where(Device.user_id == user_id).order_by(Device.id)
    )
    return list(result)


async def delete_tokens(session: AsyncSession, tokens: Collection[str]) -> None:
    """Forget tokens FCM reported dead, whoever holds them now."""
    if tokens:
        await session.execute(delete(Device).where(Device.fcm_token.in_(tokens)))


async def mark_pushed(
    session: AsyncSession, notification_ids: Collection[uuid.UUID], at: datetime
) -> None:
    if notification_ids:
        await session.execute(
            update(Notification)
            .where(Notification.id.in_(notification_ids))
            .values(pushed_at=at)
            .execution_options(synchronize_session=False)
        )


async def list_for_user(
    session: AsyncSession, user_id: uuid.UUID, *, limit: int, offset: int
) -> list[Notification]:
    """Newest first."""
    result = await session.scalars(
        select(Notification)
        .where(Notification.user_id == user_id)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result)
