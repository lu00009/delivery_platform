"""Delivery zones: polygons, drawn by admins, that the platform delivers to.

Checkout will accept a drop-off point only when ``is_point_served`` is true,
so with no active zone nothing can be ordered.

A polygon is checked in three steps: its GeoJSON shape (schema), every
position inside Ethiopia (422 ``ZONE_OUTSIDE_ETHIOPIA``) and PostGIS
``ST_IsValid`` (422 ``INVALID_POLYGON`` with ``details.reason``, e.g. a
self-intersection). Edits and deletes lock the zone row.
"""

import json
import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import Page, PageParams
from app.modules.addresses.service import LATITUDE_RANGE, LONGITUDE_RANGE
from app.modules.audit.dependencies import AdminActor
from app.modules.audit.service import record_admin_action
from app.modules.zones import repository
from app.modules.zones.errors import (
    InvalidPolygon,
    ZoneNameTaken,
    ZoneNotFound,
    ZoneOutsideEthiopia,
)
from app.modules.zones.models import DeliveryZone
from app.modules.zones.schemas import (
    GeoJsonPolygon,
    GeoJsonPolygonOut,
    ZoneCheckOut,
    ZoneCreateIn,
    ZoneOut,
    ZoneUpdateIn,
)

AUDIT_ENTITY_TYPE = "delivery_zone"


def _out(zone: DeliveryZone) -> ZoneOut:
    return ZoneOut(
        id=zone.id,
        name=zone.name,
        polygon=GeoJsonPolygonOut.model_validate_json(zone.polygon_geojson),
        is_active=zone.is_active,
        created_at=zone.created_at,
        updated_at=zone.updated_at,
    )


def _audit_snapshot(zone: DeliveryZone) -> dict[str, Any]:
    return {
        "name": zone.name,
        "is_active": zone.is_active,
        "polygon": json.loads(zone.polygon_geojson),
    }


async def _polygon_wkt(session: AsyncSession, polygon: GeoJsonPolygon) -> str:
    lat_min, lat_max = LATITUDE_RANGE
    lng_min, lng_max = LONGITUDE_RANGE
    for ring in polygon.coordinates:
        for lng, lat in ring:
            if not (lng_min <= lng <= lng_max and lat_min <= lat <= lat_max):
                raise ZoneOutsideEthiopia(
                    details={
                        "position": [lng, lat],
                        "longitude_range": list(LONGITUDE_RANGE),
                        "latitude_range": list(LATITUDE_RANGE),
                    }
                )
    wkt = repository.polygon_wkt(polygon.coordinates)
    valid, reason = await repository.validity(session, wkt)
    if not valid:
        raise InvalidPolygon(details={"reason": reason})
    return wkt


async def _get(session: AsyncSession, zone_id: uuid.UUID, *, for_update: bool) -> DeliveryZone:
    zone = await repository.get(session, zone_id, for_update=for_update)
    if zone is None:
        raise ZoneNotFound()
    return zone


async def list_zones(session: AsyncSession, page: PageParams) -> Page[ZoneOut]:
    rows = await repository.list_zones(session, limit=page.fetch_limit, offset=page.offset)
    return page.build([_out(z) for z in rows])


async def get_zone(session: AsyncSession, zone_id: uuid.UUID) -> ZoneOut:
    return _out(await _get(session, zone_id, for_update=False))


async def create_zone(session: AsyncSession, actor: AdminActor, data: ZoneCreateIn) -> ZoneOut:
    wkt = await _polygon_wkt(session, data.polygon)
    zone = DeliveryZone(
        name=data.name, polygon=repository.polygon_element(wkt), is_active=data.is_active
    )
    try:
        zone = await repository.add(session, zone)
    except repository.NameTaken:
        raise ZoneNameTaken() from None
    await record_admin_action(
        session,
        actor,
        action=f"{AUDIT_ENTITY_TYPE}.create",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=zone.id,
        before=None,
        after=_audit_snapshot(zone),
    )
    return _out(zone)


async def update_zone(
    session: AsyncSession, actor: AdminActor, zone_id: uuid.UUID, data: ZoneUpdateIn
) -> ZoneOut:
    zone = await _get(session, zone_id, for_update=True)
    before = _audit_snapshot(zone)
    if data.name is not None:
        zone.name = data.name
    if data.polygon is not None:
        zone.polygon = repository.polygon_element(await _polygon_wkt(session, data.polygon))
    if data.is_active is not None:
        zone.is_active = data.is_active
    try:
        zone = await repository.save(session, zone)
    except repository.NameTaken:
        raise ZoneNameTaken() from None
    await record_admin_action(
        session,
        actor,
        action=f"{AUDIT_ENTITY_TYPE}.update",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=zone.id,
        before=before,
        after=_audit_snapshot(zone),
    )
    return _out(zone)


async def delete_zone(session: AsyncSession, actor: AdminActor, zone_id: uuid.UUID) -> None:
    zone = await _get(session, zone_id, for_update=True)
    before = _audit_snapshot(zone)
    await repository.remove(session, zone)
    await record_admin_action(
        session,
        actor,
        action=f"{AUDIT_ENTITY_TYPE}.delete",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=zone_id,
        before=before,
        after=None,
    )


async def is_point_served(session: AsyncSession, latitude: float, longitude: float) -> bool:
    """True when the point is inside (or on the edge of) an active delivery zone."""
    return await repository.point_in_active_zone(session, latitude, longitude)


async def check_point(session: AsyncSession, latitude: float, longitude: float) -> ZoneCheckOut:
    return ZoneCheckOut(inside=await is_point_served(session, latitude, longitude))


async def area_name(session: AsyncSession, latitude: float, longitude: float) -> str | None:
    """A rough place name for the point (its active zone), safe to show before an address."""
    return await repository.active_zone_name_at(session, latitude, longitude)


async def are_points_served(
    session: AsyncSession, points: Sequence[tuple[float, float]]
) -> list[bool]:
    """``is_point_served`` for several ``(latitude, longitude)`` points, in one query."""
    return await repository.points_in_active_zones(session, points) if points else []


async def active_bounds(session: AsyncSession) -> tuple[float, float, float, float] | None:
    """(west, south, east, north) around every active zone; None when there is none."""
    return await repository.active_bounds(session)
