from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends
from redis.asyncio import Redis

from app.core.errors import ErrorResponse
from app.core.redis import get_redis
from app.db.session import SessionDep
from app.modules.admins.dependencies import SettingsEdit
from app.modules.platform_settings import service
from app.modules.platform_settings.schemas import (
    ParcelSettingsValues,
    PlatformSettingsOut,
    PlatformSettingsValues,
    WithdrawalSettingsValues,
)

admin_router = APIRouter(prefix="/admin/settings", tags=["admin: settings"])

RedisDep = Annotated[Redis, Depends(get_redis)]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@admin_router.get("", response_model=PlatformSettingsOut, responses=_errors(401, 403))
async def get_settings(_: SettingsEdit, session: SessionDep) -> PlatformSettingsOut:
    """The settings in force (the latest version)."""
    return await service.get_settings_for_admin(session)


@admin_router.put("", response_model=PlatformSettingsOut, responses=_errors(401, 403, 422))
async def update_settings(
    body: PlatformSettingsValues,
    actor: SettingsEdit,
    session: SessionDep,
    redis: RedisDep,
    background_tasks: BackgroundTasks,
) -> PlatformSettingsOut:
    """Replace every setting but ``parcels`` and ``withdrawals``. Each change creates a new
    version; audited with before/after. Those two groups are kept as they are.

    Sending the values already in force returns the current version unchanged.
    """
    return await service.update_settings(session, redis, background_tasks, actor, body)


@admin_router.put("/parcels", response_model=PlatformSettingsOut, responses=_errors(401, 403, 422))
async def update_parcel_settings(
    body: ParcelSettingsValues,
    actor: SettingsEdit,
    session: SessionDep,
    redis: RedisDep,
    background_tasks: BackgroundTasks,
) -> PlatformSettingsOut:
    """Replace every parcel (AdamaGo Send) setting. Creates a new version like ``PUT
    /admin/settings``, audited with before/after; the other settings are kept as they are.

    Sending the values already in force returns the current version unchanged.
    """
    return await service.update_parcel_settings(session, redis, background_tasks, actor, body)


@admin_router.put(
    "/withdrawals", response_model=PlatformSettingsOut, responses=_errors(401, 403, 422)
)
async def update_withdrawal_settings(
    body: WithdrawalSettingsValues,
    actor: SettingsEdit,
    session: SessionDep,
    redis: RedisDep,
    background_tasks: BackgroundTasks,
) -> PlatformSettingsOut:
    """Replace the withdrawal settings: minimum, withdrawals per day and fee. Creates a new
    version like ``PUT /admin/settings``, audited with before/after; the rest is kept.

    Sending the values already in force returns the current version unchanged.
    """
    return await service.update_withdrawal_settings(session, redis, background_tasks, actor, body)
