import uuid

from geoalchemy2 import WKTElement
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.addresses.models import WGS84_SRID, Address


def point(latitude: float, longitude: float) -> WKTElement:
    # WKT is "x y", i.e. longitude first.
    return WKTElement(f"POINT({longitude!r} {latitude!r})", srid=WGS84_SRID)


async def list_for_user(session: AsyncSession, user_id: uuid.UUID) -> list[Address]:
    result = await session.scalars(
        select(Address)
        .where(Address.user_id == user_id)
        .order_by(Address.is_default.desc(), Address.created_at, Address.id)
    )
    return list(result)


async def count_for_user(session: AsyncSession, user_id: uuid.UUID) -> int:
    count = await session.scalar(
        select(func.count()).select_from(Address).where(Address.user_id == user_id)
    )
    return count or 0


async def get_for_user(
    session: AsyncSession, user_id: uuid.UUID, address_id: uuid.UUID
) -> Address | None:
    """The address only if ``user_id`` owns it."""
    return await session.scalar(
        select(Address).where(Address.id == address_id, Address.user_id == user_id)
    )


async def clear_default(
    session: AsyncSession, user_id: uuid.UUID, *, except_id: uuid.UUID | None = None
) -> None:
    statement = (
        update(Address)
        .where(Address.user_id == user_id, Address.is_default.is_(True))
        .values(is_default=False)
        .execution_options(synchronize_session="fetch")
    )
    if except_id is not None:
        statement = statement.where(Address.id != except_id)
    await session.execute(statement)


async def add(session: AsyncSession, address: Address) -> Address:
    session.add(address)
    await session.flush()
    await session.refresh(address)  # loads the computed latitude / longitude
    return address


async def save(session: AsyncSession, address: Address) -> Address:
    await session.flush()
    await session.refresh(address)
    return address


async def delete(session: AsyncSession, address: Address) -> None:
    await session.delete(address)
    await session.flush()


async def promote_latest_to_default(session: AsyncSession, user_id: uuid.UUID) -> None:
    """Make the user's most recently added address the default (none left: nothing)."""
    latest = (
        select(Address.id)
        .where(Address.user_id == user_id)
        .order_by(Address.created_at.desc(), Address.id.desc())
        .limit(1)
        .scalar_subquery()
    )
    await session.execute(
        update(Address)
        .where(Address.id == latest)
        .values(is_default=True)
        .execution_options(synchronize_session="fetch")
    )
