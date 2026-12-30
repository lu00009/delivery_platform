"""Admin-configurable platform settings: fees, commission, timeouts and limits.

The settings are versioned: every change inserts a new ``platform_settings``
row with the next version and the latest row is in force. Saves take a
transaction-level advisory lock, so two admins saving at once get consecutive
versions instead of a unique violation.

Code that prices or dispatches orders reads the settings with
``get_current_settings`` (Redis, 60 s) and records ``snapshot.version``.

The parcel (AdamaGo Send) and withdrawal settings live in the same versioned
rows but are saved on their own (``update_parcel_settings``,
``update_withdrawal_settings``); each save carries the other groups' values
over unchanged into the new version.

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
from app.modules.platform_settings.models import (
    PARCEL_SIZE_PRICING_FIELDS,
    PARCEL_SIZES,
    PlatformSettings,
)
from app.modules.platform_settings.schemas import (
    ParcelSettingsValues,
    PlatformSettingsOut,
    PlatformSettingsSnapshot,
    PlatformSettingsValues,
    WithdrawalSettingsValues,
)

SETTINGS_LOCK_KEY = 7_401_002
AUDIT_ENTITY_TYPE = "platform_settings"
METERS_PER_KM = 1_000


def _values(row: PlatformSettings) -> dict[str, Any]:
    return {name: getattr(row, name) for name in PlatformSettingsValues.model_fields}


# Parcel settings field -> column, for the fields that are not per size.
_PARCEL_COLUMNS = {
    "enabled": "parcels_enabled",
    "free_wait_min": "parcel_free_wait_min",
    "wait_fee_per_min_santim": "parcel_wait_fee_per_min_santim",
    "cancellation_fee_santim": "parcel_cancellation_fee_santim",
    "return_fee_bps": "parcel_return_fee_bps",
    "max_declared_value_santim": "parcel_max_declared_value_santim",
    "courier_share_bps": "parcel_courier_share_bps",
}


def parcel_values(row: PlatformSettings) -> ParcelSettingsValues:
    """The parcel settings of a version, from its ``parcel*`` columns."""
    return ParcelSettingsValues.model_validate(
        {
            **{field: getattr(row, column) for field, column in _PARCEL_COLUMNS.items()},
            "sizes": {
                size: {f: getattr(row, f"parcel_{size}_{f}") for f in PARCEL_SIZE_PRICING_FIELDS}
                for size in PARCEL_SIZES
            },
        }
    )


def parcel_columns(values: ParcelSettingsValues) -> dict[str, Any]:
    """``values`` as ``PlatformSettings`` column values (the inverse of ``parcel_values``)."""
    columns = {column: getattr(values, field) for field, column in _PARCEL_COLUMNS.items()}
    for size in PARCEL_SIZES:
        pricing = getattr(values.sizes, size)
        for f in PARCEL_SIZE_PRICING_FIELDS:
            columns[f"parcel_{size}_{f}"] = getattr(pricing, f)
    return columns


def withdrawal_values(row: PlatformSettings) -> WithdrawalSettingsValues:
    return WithdrawalSettingsValues(
        **{name: getattr(row, name) for name in WithdrawalSettingsValues.model_fields}
    )


def _all_columns(row: PlatformSettings) -> dict[str, Any]:
    """Every setting of a version, as column values to carry into the next one."""
    return {
        **_values(row),
        **parcel_columns(parcel_values(row)),
        **withdrawal_values(row).model_dump(),
    }


def _snapshot(row: PlatformSettings) -> PlatformSettingsSnapshot:
    return PlatformSettingsSnapshot(
        id=row.id,
        version=row.version,
        parcels=parcel_values(row),
        withdrawals=withdrawal_values(row),
        **_values(row),
    )


def _out(row: PlatformSettings) -> PlatformSettingsOut:
    return PlatformSettingsOut(
        id=row.id,
        version=row.version,
        created_at=row.created_at,
        created_by_user_id=row.created_by_user_id,
        parcels=parcel_values(row),
        withdrawals=withdrawal_values(row),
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


async def _save_version(
    session: AsyncSession,
    redis: Redis,
    background_tasks: BackgroundTasks,
    actor: AdminActor,
    current: PlatformSettings,
    columns: dict[str, Any],
) -> PlatformSettingsOut:
    """Insert ``columns`` as the version after ``current``; audited and the cache cleared."""
    row = await repository.add(
        session,
        PlatformSettings(version=current.version + 1, created_by_user_id=actor.user.id, **columns),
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


async def update_settings(
    session: AsyncSession,
    redis: Redis,
    background_tasks: BackgroundTasks,
    actor: AdminActor,
    data: PlatformSettingsValues,
) -> PlatformSettingsOut:
    """Save ``data`` as the next version, audited with the values before and after.

    The parcel and withdrawal settings are carried over unchanged. Sending the values already
    in force changes nothing: no version, no audit row.
    """
    await repository.lock_versions(session, SETTINGS_LOCK_KEY)
    current = await _latest(session)
    if _values(current) == data.model_dump():
        return _out(current)
    columns = {**_all_columns(current), **data.model_dump()}
    return await _save_version(session, redis, background_tasks, actor, current, columns)


async def update_parcel_settings(
    session: AsyncSession,
    redis: Redis,
    background_tasks: BackgroundTasks,
    actor: AdminActor,
    data: ParcelSettingsValues,
) -> PlatformSettingsOut:
    """Save ``data`` as the parcel settings of the next version; the rest is carried over.

    Audited like ``update_settings``; the values already in force change nothing.
    """
    await repository.lock_versions(session, SETTINGS_LOCK_KEY)
    current = await _latest(session)
    if parcel_values(current) == data:
        return _out(current)
    columns = {**_all_columns(current), **parcel_columns(data)}
    return await _save_version(session, redis, background_tasks, actor, current, columns)


async def update_withdrawal_settings(
    session: AsyncSession,
    redis: Redis,
    background_tasks: BackgroundTasks,
    actor: AdminActor,
    data: WithdrawalSettingsValues,
) -> PlatformSettingsOut:
    """Save ``data`` as the withdrawal settings of the next version; the rest is carried over.

    Audited like ``update_settings``; the values already in force change nothing.
    """
    await repository.lock_versions(session, SETTINGS_LOCK_KEY)
    current = await _latest(session)
    if withdrawal_values(current) == data:
        return _out(current)
    columns = {**_all_columns(current), **data.model_dump()}
    return await _save_version(session, redis, background_tasks, actor, current, columns)


async def withdrawal_settings(session: AsyncSession) -> WithdrawalSettingsValues:
    """The withdrawal settings in force, always from the database: money is checked with them."""
    return withdrawal_values(await _latest(session))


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


async def parcel_settings_of_version(session: AsyncSession, version: int) -> ParcelSettingsValues:
    """The parcel settings of ``version``: what a parcel priced with it was promised."""
    row = await repository.get_version(session, version)
    if row is None:  # parcels reference versions that exist; never deleted
        raise RuntimeError(f"platform settings version {version} not found")
    return parcel_values(row)
