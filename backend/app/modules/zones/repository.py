import uuid
from collections.abc import Sequence
from typing import Any

from geoalchemy2 import Geography, WKTElement
from sqlalchemy import cast, exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.zones.models import WGS84_SRID, DeliveryZone

NAME_UNIQUE_CONSTRAINT = "uq_delivery_zones_name"


class NameTaken(Exception):
    """The ``delivery_zones.name`` unique constraint refused the write."""


def polygon_wkt(rings: Sequence[Sequence[tuple[float, float]]]) -> str:
    """WKT for a polygon of ``(longitude, latitude)`` rings (WKT is "x y" too)."""
    parts = ", ".join(
        "(" + ", ".join(f"{lng!r} {lat!r}" for lng, lat in ring) + ")" for ring in rings
    )
    return f"POLYGON({parts})"


def polygon_element(wkt: str) -> WKTElement:
    return WKTElement(wkt, srid=WGS84_SRID)


async def validity(session: AsyncSession, wkt: str) -> tuple[bool, str]:
    """PostGIS's ST_IsValid and ST_IsValidReason for the polygon, as planar geometry."""
    geometry = func.ST_GeomFromText(wkt, WGS84_SRID)
    row = (
        await session.execute(select(func.ST_IsValid(geometry), func.ST_IsValidReason(geometry)))
    ).one()
    return bool(row[0]), str(row[1])


async def list_zones(session: AsyncSession, *, limit: int, offset: int) -> list[DeliveryZone]:
    result = await session.scalars(
        select(DeliveryZone)
        .order_by(DeliveryZone.name, DeliveryZone.id)
        .limit(limit)
        .offset(offset)
    )
    return list(result)


async def get(
    session: AsyncSession, zone_id: uuid.UUID, *, for_update: bool = False
) -> DeliveryZone | None:
    statement = select(DeliveryZone).where(DeliveryZone.id == zone_id)
    if for_update:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    return await session.scalar(statement)


async def _flush_and_refresh(session: AsyncSession, zone: DeliveryZone) -> DeliveryZone:
    """Flush in a savepoint, so a duplicate name leaves the transaction usable."""
    try:
        async with session.begin_nested():
            await session.flush()
    except IntegrityError as exc:
        if NAME_UNIQUE_CONSTRAINT in str(exc.orig):
            raise NameTaken from exc
        raise
    await session.refresh(zone)  # reloads polygon_geojson
    return zone


async def add(session: AsyncSession, zone: DeliveryZone) -> DeliveryZone:
    session.add(zone)
    return await _flush_and_refresh(session, zone)


async def save(session: AsyncSession, zone: DeliveryZone) -> DeliveryZone:
    return await _flush_and_refresh(session, zone)


async def remove(session: AsyncSession, zone: DeliveryZone) -> None:
    await session.delete(zone)
    await session.flush()


async def point_in_active_zone(session: AsyncSession, latitude: float, longitude: float) -> bool:
    here: Any = cast(
        func.ST_SetSRID(func.ST_MakePoint(longitude, latitude), WGS84_SRID),
        Geography(geometry_type="POINT", srid=WGS84_SRID),
    )
    inside = await session.scalar(
        select(
            exists().where(
                DeliveryZone.is_active.is_(True), func.ST_Covers(DeliveryZone.polygon, here)
            )
        )
    )
    return bool(inside)


async def active_zone_name_at(
    session: AsyncSession, latitude: float, longitude: float
) -> str | None:
    """The name of the smallest active zone covering the point, if any."""
    here: Any = cast(
        func.ST_SetSRID(func.ST_MakePoint(longitude, latitude), WGS84_SRID),
        Geography(geometry_type="POINT", srid=WGS84_SRID),
    )
    name: str | None = await session.scalar(
        select(DeliveryZone.name)
        .where(DeliveryZone.is_active.is_(True), func.ST_Covers(DeliveryZone.polygon, here))
        .order_by(func.ST_Area(DeliveryZone.polygon), DeliveryZone.name)
        .limit(1)
    )
    return name


async def points_in_active_zones(
    session: AsyncSession, points: Sequence[tuple[float, float]]
) -> list[bool]:
    """Whether each ``(latitude, longitude)`` is in an active zone."""

    def covered(latitude: float, longitude: float) -> Any:
        here: Any = cast(
            func.ST_SetSRID(func.ST_MakePoint(longitude, latitude), WGS84_SRID),
            Geography(geometry_type="POINT", srid=WGS84_SRID),
        )
        return exists().where(
            DeliveryZone.is_active.is_(True), func.ST_Covers(DeliveryZone.polygon, here)
        )

    row = (await session.execute(select(*(covered(lat, lng) for lat, lng in points)))).one()
    return [bool(value) for value in row]


async def active_bounds(session: AsyncSession) -> tuple[float, float, float, float] | None:
    box = func.ST_Extent(func.geometry(DeliveryZone.polygon))
    row = (
        await session.execute(
            select(
                func.ST_XMin(box), func.ST_YMin(box), func.ST_XMax(box), func.ST_YMax(box)
            ).where(DeliveryZone.is_active.is_(True))
        )
    ).one()
    if row[0] is None:
        return None
    return (float(row[0]), float(row[1]), float(row[2]), float(row[3]))
