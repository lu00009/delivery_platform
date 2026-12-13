from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.devices import repository
from app.modules.devices.errors import AppRoleMismatch
from app.modules.devices.models import Device, DeviceApp
from app.modules.devices.schemas import DeviceOut, DeviceRegisterIn
from app.modules.users.models import User, UserRole

# The app each role signs in to. Admins use the web admin and get no pushes.
APP_FOR_ROLE: dict[UserRole, DeviceApp] = {
    UserRole.CUSTOMER: DeviceApp.CUSTOMER,
    UserRole.COURIER: DeviceApp.COURIER,
    UserRole.MERCHANT_OWNER: DeviceApp.MERCHANT,
    UserRole.MERCHANT_STAFF: DeviceApp.MERCHANT,
}


def _device_out(device: Device) -> DeviceOut:
    return DeviceOut(
        id=device.id,
        platform=device.platform,
        app=device.app,
        created_at=device.created_at,
        updated_at=device.updated_at,
    )


async def register(session: AsyncSession, user: User, data: DeviceRegisterIn) -> DeviceOut:
    """Upsert by token: a token already registered (by anyone) moves to this user."""
    if APP_FOR_ROLE.get(user.role) is not data.app:
        raise AppRoleMismatch()
    device = await repository.upsert(
        session,
        user_id=user.id,
        fcm_token=data.fcm_token,
        platform=data.platform,
        app=data.app,
    )
    return _device_out(device)


async def unregister(session: AsyncSession, user: User, *, fcm_token: str) -> None:
    """Remove the caller's token. Unknown tokens and other users' tokens are ignored."""
    await repository.delete_for_user(session, user_id=user.id, fcm_token=fcm_token)
