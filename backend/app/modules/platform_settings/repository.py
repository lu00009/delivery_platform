from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.platform_settings.models import PlatformSettings


async def lock_versions(session: AsyncSession, key: int) -> None:
    """Serialise writers until the transaction ends, so two saves never pick the same version."""
    await session.execute(select(func.pg_advisory_xact_lock(key)))


async def get_latest(session: AsyncSession) -> PlatformSettings | None:
    return await session.scalar(
        select(PlatformSettings).order_by(PlatformSettings.version.desc()).limit(1)
    )


async def add(session: AsyncSession, row: PlatformSettings) -> PlatformSettings:
    session.add(row)
    await session.flush()
    return row


async def get_version(session: AsyncSession, version: int) -> PlatformSettings | None:
    """One version's row (versions are never deleted)."""
    return await session.scalar(select(PlatformSettings).where(PlatformSettings.version == version))
