import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.devices.models import Device, DeviceApp, DevicePlatform
from app.modules.notifications.models import Notification
from app.modules.orders.models import OrderEvent
from app.modules.users.models import User

NOTIFICATIONS_URL = "/api/v1/notifications"


async def add_device(session: AsyncSession, user: User, token: str, app: DeviceApp) -> Device:
    device = Device(user_id=user.id, fcm_token=token, platform=DevicePlatform.ANDROID, app=app)
    session.add(device)
    await session.flush()
    return device


async def tokens_of(session: AsyncSession, user: User) -> set[str]:
    result = await session.scalars(select(Device.fcm_token).where(Device.user_id == user.id))
    return set(result)


async def notifications_of(session: AsyncSession, user: User) -> list[Notification]:
    result = await session.scalars(
        select(Notification)
        .where(Notification.user_id == user.id)
        .order_by(Notification.created_at, Notification.id)
        .execution_options(populate_existing=True)
    )
    return list(result)


async def last_payload(
    session: AsyncSession, order_id: uuid.UUID, event_type: str
) -> dict[str, Any]:
    """The newest outbox payload of ``event_type`` for the order."""
    row = await session.scalar(
        select(OrderEvent)
        .where(OrderEvent.order_id == order_id, OrderEvent.event_type == event_type)
        .order_by(OrderEvent.id.desc())
        .limit(1)
    )
    assert row is not None, event_type
    return dict(row.payload)
