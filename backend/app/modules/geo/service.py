"""Place search for the address pickers, pin names, and the landmarks admins keep.

``search`` merges, in this order: landmarks, the user's own saved addresses
and recent drop-offs, and an external geocoder (``app/core/geocoder.py``).
Places outside every active zone come last with ``in_zone`` false. The
geocoder only adds to the list: when it fails, the rest is returned.

Only the geocoder's answers are cached (24 h per query, and only when its
terms allow it). Landmarks are read live, so an admin's edit shows at once,
and one user's own places never reach another.
"""

import hashlib
import json
import uuid
from collections.abc import Iterable
from typing import Any

import structlog
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.geocoder import (
    BoundingBox,
    GeocodedPlace,
    GeocodeQuery,
    GeocoderError,
    GeocoderProvider,
)
from app.core.pagination import Page, PageParams
from app.core.rate_limit import Limit, hit
from app.modules.addresses import repository as addresses_repository
from app.modules.addresses.service import check_in_range
from app.modules.audit.dependencies import AdminActor
from app.modules.audit.service import record_admin_action
from app.modules.geo import repository
from app.modules.geo.errors import LandmarkNotFound
from app.modules.geo.models import Landmark, LandmarkCategory
from app.modules.geo.schemas import (
    MAX_PLACES,
    FoundPlaceOut,
    LandmarkCreateIn,
    LandmarkOut,
    LandmarkUpdateIn,
    PlaceSearchOut,
    PlaceSource,
    ReverseOut,
    ReverseSource,
)
from app.modules.users.models import Language, User
from app.modules.zones import service as zones_service

logger = structlog.get_logger(__name__)

SEARCHES_PER_MINUTE = 30
GEOCODER_CACHE_SECONDS = 24 * 3600
# How far the geocoder looks past the zones' edges, in degrees (about 5 km):
# a place just outside is then shown as "outside delivery area", not missing.
BOUNDS_MARGIN = 0.05
# About 1 km: enough to rank results, without telling a provider where the user is.
SHARED_POINT_DECIMALS = 2
# A landmark this close names a pin.
NEAR_LANDMARK_M = 700
# About 11 m: the same place saved, ordered to, or listed twice.
SAME_POINT_DECIMALS = 4
AUDIT_ENTITY_TYPE = "landmark"


def _name(landmark: Landmark, language: Language) -> str:
    localised = {Language.AM: landmark.name_am, Language.OM: landmark.name_om}.get(language)
    return localised or landmark.name_en


# ---------------------------------------------------------------------------
# Search


def _cache_key(provider: str, query: GeocodeQuery) -> str:
    box = query.bounds
    parts = [
        query.text.casefold(),
        query.language,
        query.latitude,
        query.longitude,
        *(round(edge, 3) for edge in (box.west, box.south, box.east, box.north)),
    ]
    digest = hashlib.sha256(json.dumps(parts).encode()).hexdigest()
    return f"geo:search:{provider}:{digest}"


async def _geocode(
    redis: Redis, geocoder: GeocoderProvider, query: GeocodeQuery
) -> list[GeocodedPlace]:
    """The geocoder's places, or none when it fails."""
    key = _cache_key(geocoder.name, query)
    if geocoder.cacheable and (cached := await redis.get(key)) is not None:
        return [GeocodedPlace(*fields) for fields in json.loads(cached)]
    try:
        places = await geocoder.search(query)
    except GeocoderError as exc:
        logger.warning("geocoder_failed", provider=geocoder.name, reason=str(exc))
        return []
    if geocoder.cacheable:
        fields = [[p.name, p.area, p.latitude, p.longitude] for p in places]
        await redis.set(key, json.dumps(fields), ex=GEOCODER_CACHE_SECONDS)
    return places


async def _own_places(session: AsyncSession, user: User, q: str) -> list[FoundPlaceOut]:
    saved = await repository.search_saved_addresses(session, user.id, q)
    # More than are shown: the same address is often ordered to again and again.
    recent = await repository.search_recent_dropoffs(session, user.id, q, limit=5 * MAX_PLACES)
    found = [(PlaceSource.SAVED_ADDRESS, p) for p in saved]
    found += [(PlaceSource.RECENT, p) for p in recent]
    return [
        FoundPlaceOut(
            name=place.address_text,
            area=place.landmark,
            lat=place.latitude,
            lng=place.longitude,
            source=source,
            category=None,
            in_zone=False,  # set by _with_zones
        )
        for source, place in found
    ]


async def _with_zones(session: AsyncSession, places: list[FoundPlaceOut]) -> list[FoundPlaceOut]:
    served = await zones_service.are_points_served(session, [(p.lat, p.lng) for p in places])
    return [
        place.model_copy(update={"in_zone": inside})
        for place, inside in zip(places, served, strict=True)
    ]


def _merge(places: Iterable[FoundPlaceOut]) -> list[FoundPlaceOut]:
    """Without repeats, the served places first, otherwise in the order given."""
    seen: set[object] = set()
    unique: list[FoundPlaceOut] = []
    for place in places:
        point = (round(place.lat, SAME_POINT_DECIMALS), round(place.lng, SAME_POINT_DECIMALS))
        # The same name within about 1 km is the same place from another source.
        named = (place.name.casefold(), round(place.lat, 2), round(place.lng, 2))
        if point in seen or named in seen:
            continue
        seen |= {point, named}
        unique.append(place)
    return sorted(unique, key=lambda p: not p.in_zone)[:MAX_PLACES]


async def search(
    session: AsyncSession,
    redis: Redis,
    geocoder: GeocoderProvider,
    user: User,
    language: Language,
    *,
    q: str,
    latitude: float,
    longitude: float,
) -> PlaceSearchOut:
    await hit(redis, Limit(f"rl:geo:search:{user.id}", SEARCHES_PER_MINUTE, 60))
    text = " ".join(q.split())
    await repository.use_search_threshold(session)
    landmarks = [
        FoundPlaceOut(
            name=_name(landmark, language),
            area=zone,
            lat=landmark.latitude,
            lng=landmark.longitude,
            source=PlaceSource.LANDMARK,
            category=landmark.category,
            in_zone=in_zone,
        )
        for landmark, in_zone, zone in await repository.search_landmarks(
            session, text, latitude=latitude, longitude=longitude, limit=MAX_PLACES
        )
    ]
    own = await _with_zones(session, await _own_places(session, user, text))
    places = _merge([*landmarks, *own])

    bounds = await zones_service.active_bounds(session)
    full = len(places) == MAX_PLACES and all(p.in_zone for p in places)
    if bounds is None or full:
        return PlaceSearchOut(items=places, attribution=None)

    west, south, east, north = bounds
    query = GeocodeQuery(
        text=text,
        latitude=round(latitude, SHARED_POINT_DECIMALS),
        longitude=round(longitude, SHARED_POINT_DECIMALS),
        bounds=BoundingBox(
            west - BOUNDS_MARGIN, south - BOUNDS_MARGIN, east + BOUNDS_MARGIN, north + BOUNDS_MARGIN
        ),
        language=language.value,
        limit=MAX_PLACES,
    )
    await repository.release_connection(session)
    outside_places = [
        FoundPlaceOut(
            name=place.name,
            area=place.area,
            lat=place.latitude,
            lng=place.longitude,
            source=PlaceSource.GEOCODER,
            category=None,
            in_zone=False,  # set by _with_zones
        )
        for place in await _geocode(redis, geocoder, query)
    ]
    places = _merge([*landmarks, *own, *await _with_zones(session, outside_places)])
    credited = any(place.source is PlaceSource.GEOCODER for place in places)
    return PlaceSearchOut(items=places, attribution=geocoder.attribution if credited else None)


async def reverse(
    session: AsyncSession, language: Language, latitude: float, longitude: float
) -> ReverseOut:
    """A name for a pin: the nearest landmark, else the delivery zone it is in, else nothing."""
    nearest = await repository.nearest_landmark(
        session, latitude, longitude, within_m=NEAR_LANDMARK_M
    )
    if nearest is not None:
        landmark, distance = nearest
        return ReverseOut(
            name=_name(landmark, language),
            source=ReverseSource.LANDMARK,
            distance_m=round(distance),
        )
    area = await zones_service.area_name(session, latitude, longitude)
    if area is None:
        return ReverseOut(name=None, source=None, distance_m=None)
    return ReverseOut(name=area, source=ReverseSource.AREA, distance_m=None)


# ---------------------------------------------------------------------------
# Admin


def _out(landmark: Landmark) -> LandmarkOut:
    return LandmarkOut(
        id=landmark.id,
        name_en=landmark.name_en,
        name_am=landmark.name_am,
        name_om=landmark.name_om,
        aliases=landmark.aliases,
        category=landmark.category,
        latitude=landmark.latitude,
        longitude=landmark.longitude,
        is_active=landmark.is_active,
        needs_verification=landmark.needs_verification,
        created_at=landmark.created_at,
        updated_at=landmark.updated_at,
    )


def _audit_snapshot(landmark: Landmark) -> dict[str, Any]:
    return _out(landmark).model_dump(mode="json", exclude={"id", "created_at", "updated_at"})


def _unique(aliases: list[str]) -> list[str]:
    return list({alias.casefold(): alias for alias in reversed(aliases)}.values())[::-1]


async def list_landmarks(
    session: AsyncSession,
    page: PageParams,
    *,
    q: str | None,
    category: LandmarkCategory | None,
    is_active: bool | None,
    needs_verification: bool | None,
) -> Page[LandmarkOut]:
    if q is not None:
        await repository.use_search_threshold(session)
    rows = await repository.list_landmarks(
        session,
        q=q,
        category=category,
        is_active=is_active,
        needs_verification=needs_verification,
        limit=page.fetch_limit,
        offset=page.offset,
    )
    return page.build([_out(row) for row in rows])


async def _get(session: AsyncSession, landmark_id: uuid.UUID, *, for_update: bool) -> Landmark:
    landmark = await repository.get(session, landmark_id, for_update=for_update)
    if landmark is None:
        raise LandmarkNotFound()
    return landmark


async def get_landmark(session: AsyncSession, landmark_id: uuid.UUID) -> LandmarkOut:
    return _out(await _get(session, landmark_id, for_update=False))


async def create_landmark(
    session: AsyncSession, actor: AdminActor, data: LandmarkCreateIn
) -> LandmarkOut:
    check_in_range(data.latitude, data.longitude)
    landmark = await repository.save(
        session,
        Landmark(
            name_en=data.name_en,
            name_am=data.name_am,
            name_om=data.name_om,
            aliases=_unique(data.aliases),
            category=data.category,
            location=addresses_repository.point(data.latitude, data.longitude),
            is_active=data.is_active,
            needs_verification=data.needs_verification,
        ),
    )
    await record_admin_action(
        session,
        actor,
        action=f"{AUDIT_ENTITY_TYPE}.create",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=landmark.id,
        before=None,
        after=_audit_snapshot(landmark),
    )
    return _out(landmark)


async def update_landmark(
    session: AsyncSession, actor: AdminActor, landmark_id: uuid.UUID, data: LandmarkUpdateIn
) -> LandmarkOut:
    landmark = await _get(session, landmark_id, for_update=True)
    before = _audit_snapshot(landmark)
    changes = data.model_dump(exclude_unset=True, exclude={"latitude", "longitude", "aliases"})
    for field, value in changes.items():
        setattr(landmark, field, value)
    if data.aliases is not None:
        landmark.aliases = _unique(data.aliases)
    if data.latitude is not None and data.longitude is not None:
        check_in_range(data.latitude, data.longitude)
        landmark.location = addresses_repository.point(data.latitude, data.longitude)
    landmark = await repository.save(session, landmark)
    await record_admin_action(
        session,
        actor,
        action=f"{AUDIT_ENTITY_TYPE}.update",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=landmark.id,
        before=before,
        after=_audit_snapshot(landmark),
    )
    return _out(landmark)
