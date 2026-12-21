import uuid
from datetime import datetime
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import cast, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.addresses.models import WGS84_SRID
from app.modules.parcels.models import ParcelOrder, ParcelSize, ParcelStatus, ParcelStatusHistory

SHORT_CODE_UNIQUE_CONSTRAINT = "uq_parcel_orders_short_code"


class ShortCodeTaken(Exception):
    """The ``parcel_orders.short_code`` unique constraint refused the insert."""


def _geography(latitude: float, longitude: float) -> Any:
    return cast(
        func.ST_SetSRID(func.ST_MakePoint(longitude, latitude), WGS84_SRID),
        Geography(geometry_type="POINT", srid=WGS84_SRID),
    )


async def straight_line_distance_m(
    session: AsyncSession, a: tuple[float, float], b: tuple[float, float]
) -> float:
    """Geodesic distance between two (latitude, longitude) points, metres."""
    distance = await session.scalar(select(func.ST_Distance(_geography(*a), _geography(*b))))
    if distance is None:  # only for a NULL input, which _geography never builds
        raise RuntimeError("ST_Distance returned NULL")
    return float(distance)


async def add(session: AsyncSession, parcel: ParcelOrder) -> ParcelOrder:
    """Insert in a savepoint, so a short code collision leaves the transaction usable."""
    try:
        async with session.begin_nested():
            session.add(parcel)
            await session.flush()
    except IntegrityError as exc:
        # Rolling back the savepoint leaves the parcel out of the session, ready to retry.
        if parcel in session:
            session.expunge(parcel)
        if SHORT_CODE_UNIQUE_CONSTRAINT in str(exc.orig):
            raise ShortCodeTaken from exc
        raise
    await session.refresh(parcel)  # loads the computed coordinates
    return parcel


async def add_history(session: AsyncSession, row: ParcelStatusHistory) -> None:
    session.add(row)
    await session.flush()


async def get_for_sender(
    session: AsyncSession, sender_user_id: uuid.UUID, parcel_id: uuid.UUID
) -> ParcelOrder | None:
    return await session.scalar(
        select(ParcelOrder).where(
            ParcelOrder.id == parcel_id, ParcelOrder.sender_user_id == sender_user_id
        )
    )


async def list_for_sender(
    session: AsyncSession, sender_user_id: uuid.UUID, *, limit: int, offset: int
) -> list[ParcelOrder]:
    result = await session.scalars(
        select(ParcelOrder)
        .where(ParcelOrder.sender_user_id == sender_user_id)
        .order_by(ParcelOrder.created_at.desc(), ParcelOrder.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result)


async def list_history(session: AsyncSession, parcel_id: uuid.UUID) -> list[ParcelStatusHistory]:
    result = await session.scalars(
        select(ParcelStatusHistory)
        .where(ParcelStatusHistory.parcel_id == parcel_id)
        .order_by(ParcelStatusHistory.created_at, ParcelStatusHistory.id)
    )
    return list(result)


async def list_for_admin(
    session: AsyncSession,
    *,
    status: ParcelStatus | None,
    size: ParcelSize | None,
    sender_user_id: uuid.UUID | None,
    short_code: str | None,
    created_from: datetime | None,
    created_before: datetime | None,
    limit: int,
    offset: int,
) -> list[ParcelOrder]:
    statement = select(ParcelOrder)
    if status is not None:
        statement = statement.where(ParcelOrder.status == status)
    if size is not None:
        statement = statement.where(ParcelOrder.size == size)
    if sender_user_id is not None:
        statement = statement.where(ParcelOrder.sender_user_id == sender_user_id)
    if short_code is not None:
        statement = statement.where(ParcelOrder.short_code == short_code)
    if created_from is not None:
        statement = statement.where(ParcelOrder.created_at >= created_from)
    if created_before is not None:
        statement = statement.where(ParcelOrder.created_at < created_before)
    result = await session.scalars(
        statement.order_by(ParcelOrder.created_at.desc(), ParcelOrder.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result)
