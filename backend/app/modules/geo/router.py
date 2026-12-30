import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, status
from pydantic import StringConstraints
from redis.asyncio import Redis

from app.core.errors import ErrorResponse
from app.core.geocoder import GeocoderDep
from app.core.pagination import Page, PageParamsDep
from app.core.redis import get_redis
from app.db.session import SessionDep
from app.modules.admins.dependencies import SettingsEdit
from app.modules.auth.dependencies import CurrentUser
from app.modules.auth.otp_sms import from_accept_language
from app.modules.geo import service
from app.modules.geo.models import LandmarkCategory
from app.modules.geo.schemas import (
    LandmarkCreateIn,
    LandmarkOut,
    LandmarkUpdateIn,
    PlaceSearchOut,
    ReverseOut,
)
from app.modules.users.models import Language
from app.modules.zones.router import Lat, Lng

router = APIRouter(prefix="/geo", tags=["places"])
admin_router = APIRouter(prefix="/admin/landmarks", tags=["admin: landmarks"])

SearchText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100), Query()
]
AcceptLanguage = Annotated[str | None, Header(max_length=256)]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@router.get("/search", response_model=PlaceSearchOut, responses=_errors(401, 403, 422, 429))
async def search_places(
    user: CurrentUser,
    session: SessionDep,
    redis: Annotated[Redis, Depends(get_redis)],
    geocoder: GeocoderDep,
    q: SearchText,
    lat: Lat,
    lng: Lng,
    accept_language: AcceptLanguage = None,
) -> PlaceSearchOut:
    """At most 8 places matching ``q``, small typos allowed; those near the point first.

    Landmarks, then the user's saved addresses and recent drop-offs, then an
    outside geocoder (skipped when it fails). Places outside the delivery area
    come last with ``in_zone`` false. Names are in the ``Accept-Language``
    (``am``, ``om``, ``en``), else the account's language. 30 per minute per user.
    """
    language = from_accept_language(accept_language) or user.preferred_language
    return await service.search(
        session, redis, geocoder, user, language, q=q, latitude=lat, longitude=lng
    )


@router.get("/reverse", response_model=ReverseOut, responses=_errors(422))
async def reverse_geocode(
    session: SessionDep, lat: Lat, lng: Lng, accept_language: AcceptLanguage = None
) -> ReverseOut:
    """A name for a pin: the nearest landmark, else the delivery zone. No authentication."""
    language = from_accept_language(accept_language) or Language.EN
    return await service.reverse(session, language, lat, lng)


@admin_router.get("", response_model=Page[LandmarkOut], responses=_errors(401, 403, 422))
async def list_landmarks(
    _: SettingsEdit,
    session: SessionDep,
    page: PageParamsDep,
    q: SearchText | None = None,
    category: LandmarkCategory | None = None,
    is_active: bool | None = None,
    needs_verification: bool | None = None,
) -> Page[LandmarkOut]:
    """Every landmark, inactive ones included, by English name."""
    return await service.list_landmarks(
        session,
        page,
        q=q,
        category=category,
        is_active=is_active,
        needs_verification=needs_verification,
    )


@admin_router.get(
    "/{landmark_id}", response_model=LandmarkOut, responses=_errors(401, 403, 404, 422)
)
async def get_landmark(landmark_id: uuid.UUID, _: SettingsEdit, session: SessionDep) -> LandmarkOut:
    return await service.get_landmark(session, landmark_id)


@admin_router.post(
    "",
    response_model=LandmarkOut,
    status_code=status.HTTP_201_CREATED,
    responses=_errors(401, 403, 422),
)
async def create_landmark(
    body: LandmarkCreateIn, actor: SettingsEdit, session: SessionDep
) -> LandmarkOut:
    """422 ``OUT_OF_RANGE`` for a point outside Ethiopia. Audited."""
    return await service.create_landmark(session, actor, body)


@admin_router.patch(
    "/{landmark_id}", response_model=LandmarkOut, responses=_errors(401, 403, 404, 422)
)
async def update_landmark(
    landmark_id: uuid.UUID, body: LandmarkUpdateIn, actor: SettingsEdit, session: SessionDep
) -> LandmarkOut:
    """Only the fields sent change. ``is_active`` false hides it from search. Audited."""
    return await service.update_landmark(session, actor, landmark_id, body)
