import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Query, status

from app.core.errors import ErrorResponse
from app.core.pagination import Page, PageParamsDep
from app.db.session import SessionDep
from app.modules.audit.dependencies import AdminActorDep
from app.modules.zones import service
from app.modules.zones.schemas import ZoneCheckOut, ZoneCreateIn, ZoneOut, ZoneUpdateIn

admin_router = APIRouter(prefix="/admin/zones", tags=["admin: delivery zones"])
public_router = APIRouter(prefix="/zones", tags=["delivery zones"])

Lat = Annotated[float, Query(ge=-90, le=90, allow_inf_nan=False, examples=[8.5414])]
Lng = Annotated[float, Query(ge=-180, le=180, allow_inf_nan=False, examples=[39.2689])]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@public_router.get("/check", response_model=ZoneCheckOut, responses=_errors(422))
async def check_zone(session: SessionDep, lat: Lat, lng: Lng) -> ZoneCheckOut:
    """Whether the platform delivers to this point. No authentication."""
    return await service.check_point(session, lat, lng)


@admin_router.get("", response_model=Page[ZoneOut], responses=_errors(401, 403, 422))
async def list_zones(_: AdminActorDep, session: SessionDep, page: PageParamsDep) -> Page[ZoneOut]:
    """Every zone, inactive ones included, by name."""
    return await service.list_zones(session, page)


@admin_router.get("/{zone_id}", response_model=ZoneOut, responses=_errors(401, 403, 404, 422))
async def get_zone(zone_id: uuid.UUID, _: AdminActorDep, session: SessionDep) -> ZoneOut:
    return await service.get_zone(session, zone_id)


@admin_router.post(
    "",
    response_model=ZoneOut,
    status_code=status.HTTP_201_CREATED,
    responses=_errors(401, 403, 409, 422),
)
async def create_zone(body: ZoneCreateIn, actor: AdminActorDep, session: SessionDep) -> ZoneOut:
    """``polygon`` is a GeoJSON Polygon, positions ``[longitude, latitude]``.

    422 ``ZONE_OUTSIDE_ETHIOPIA``, ``INVALID_POLYGON``; 409 ``ZONE_NAME_TAKEN``. Audited.
    """
    return await service.create_zone(session, actor, body)


@admin_router.patch(
    "/{zone_id}", response_model=ZoneOut, responses=_errors(401, 403, 404, 409, 422)
)
async def update_zone(
    zone_id: uuid.UUID, body: ZoneUpdateIn, actor: AdminActorDep, session: SessionDep
) -> ZoneOut:
    """Only the fields sent change; same polygon checks as create. Audited."""
    return await service.update_zone(session, actor, zone_id, body)


@admin_router.delete(
    "/{zone_id}", status_code=status.HTTP_204_NO_CONTENT, responses=_errors(401, 403, 404, 422)
)
async def delete_zone(zone_id: uuid.UUID, actor: AdminActorDep, session: SessionDep) -> None:
    """Audited. To stop deliveries without losing the polygon, set ``is_active`` false."""
    await service.delete_zone(session, actor, zone_id)
