import uuid

from sqlalchemy import delete, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.ids import uuid7
from app.modules.devices.models import Device, DeviceApp, DevicePlatform


async def upsert(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    fcm_token: str,
    platform: DevicePlatform,
    app: DeviceApp,
) -> Device:
    """Insert the token, or move the existing row to this user, platform and app. Atomic."""
    statement = insert(Device).values(
        id=uuid7(), user_id=user_id, fcm_token=fcm_token, platform=platform, app=app
    )
    upsert_statement = statement.on_conflict_do_update(
        index_elements=[Device.fcm_token],
        set_={
            "user_id": statement.excluded.user_id,
            "platform": statement.excluded.platform,
            "app": statement.excluded.app,
            "updated_at": func.now(),
        },
    ).returning(Device)
    device: Device | None = await session.scalar(
        upsert_statement, execution_options={"populate_existing": True}
    )
    if device is None:  # impossible: INSERT ... ON CONFLICT DO UPDATE always returns the row
        raise RuntimeError("device upsert returned no row")
    return device


async def delete_for_user(session: AsyncSession, *, user_id: uuid.UUID, fcm_token: str) -> None:
    await session.execute(
        delete(Device).where(Device.user_id == user_id, Device.fcm_token == fcm_token)
    )
