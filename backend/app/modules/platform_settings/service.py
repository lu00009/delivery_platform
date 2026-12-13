"""Admin-configurable platform settings: fees, commission, timeouts and limits.

The settings are versioned: every change inserts a new ``platform_settings``
row with the next version and the latest row is in force. Saves take a
transaction-level advisory lock, so two admins saving at once get consecutive
versions instead of a unique violation.

Code that prices or dispatches orders reads the settings with
``get_current_settings`` (Redis, 60 s) and records ``snapshot.version``.

The cache is invalidated twice on a change: in the request, before the commit,
and in a background task after the response, which runs after the commit, so
a reader that cached the old row between the two is cleared too. A reader
that reads the old row before the commit and writes it to Redis after the
second invalidation can still serve it for at most ``CACHE_TTL_SECONDS``.
"""

import math
from typing import Any

from fastapi import BackgroundTasks
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.dependencies import AdminActor
from app.modules.audit.service import record_admin_action
from app.modules.platform_settings import cache, repository
from app.modules.platform_settings.errors import PlatformSettingsMissing
from app.modules.platform_settings.models import PlatformSettings
from app.modules.platform_settings.schemas import (
    PlatformSettingsOut,
    PlatformSettingsSnapshot,
    PlatformSettingsValues,
)

SETTINGS_LOCK_KEY = 7_401_002
AUDIT_ENTITY_TYPE = "platform_settings"
METERS_PER_KM = 1_000


def _values(row: PlatformSettings) -> dict[str, Any]:
    return {name: getattr(row, name) for name in PlatformSettingsValues.model_fields}


def _snapshot(row: PlatformSettings) -> PlatformSettingsSnapshot:
    return PlatformSettingsSnapshot(id=row.id, version=row.version, **_values(row))


def _out(row: PlatformSettings) -> PlatformSettingsOut:
    return PlatformSettingsOut(
        id=row.id,
        version=row.version,
        created_at=row.created_at,
        created_by_user_id=row.created_by_user_id,
        **_values(row),
    )


def _audit_snapshot(row: PlatformSettings) -> dict[str, Any]:
    return _snapshot(row).model_dump(mode="json", exclude={"id"})


async def _latest(session: AsyncSession) -> PlatformSettings:
    row = await repository.get_latest(session)
    if row is None:
        raise PlatformSettingsMissing()
    return row


async def get_current_settings(session: AsyncSession, redis: Redis) -> PlatformSettingsSnapshot:
    """The settings in force, from Redis when cached there (60 s), else from the database."""
    cached = await cache.read(redis)
    if cached is not None:
        return cached
    snapshot = _snapshot(await _latest(session))
    await cache.write(redis, snapshot)
    return snapshot


async def get_settings_for_admin(session: AsyncSession) -> PlatformSettingsOut:
    """Always from the database: an admin about to edit must see the latest version."""
    return _out(await _latest(session))


async def update_settings(
    session: AsyncSession,
    redis: Redis,
    background_tasks: BackgroundTasks,
    actor: AdminActor,
    data: PlatformSettingsValues,
) -> PlatformSettingsOut:
    """Save ``data`` as the next version, audited with the values before and after.

    Sending the values already in force changes nothing: no version, no audit row.
    """
    await repository.lock_versions(session, SETTINGS_LOCK_KEY)
    current = await _latest(session)
    if _values(current) == data.model_dump():
        return _out(current)
    row = await repository.add(
        session,
        PlatformSettings(
            version=current.version + 1, created_by_user_id=actor.user.id, **data.model_dump()
        ),
    )
    await record_admin_action(
        session,
        actor,
        action=f"{AUDIT_ENTITY_TYPE}.update",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=row.id,
        before=_audit_snapshot(current),
        after=_audit_snapshot(row),
    )
    await cache.invalidate(redis)
    background_tasks.add_task(cache.invalidate, redis)
    return _out(row)


def quote_delivery_fee(distance_m: float, settings: PlatformSettingsValues) -> int:
    """The delivery fee in santim for a trip of ``distance_m`` metres. Pure.

    The base fee covers ``delivery_base_km``; every metre beyond it costs
    ``delivery_per_km_santim / 1000``, rounded up to the santim; the total is
    capped at ``delivery_max_fee_santim``. The distance is rounded up to the
    metre. ``max_delivery_distance_km`` is not checked here.
    """
    if not math.isfinite(distance_m) or distance_m < 0:
        raise ValueError("distance_m must be a finite, non-negative number")
    meters = math.ceil(distance_m)
    # Exact: delivery_base_km has at most two decimals.
    base_m = int(settings.delivery_base_km * METERS_PER_KM)
    extra_m = max(0, meters - base_m)
    extra_santim = -(-extra_m * settings.delivery_per_km_santim // METERS_PER_KM)
    return min(settings.delivery_base_fee_santim + extra_santim, settings.delivery_max_fee_santim)
