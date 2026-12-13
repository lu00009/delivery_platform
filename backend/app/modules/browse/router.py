from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import StringConstraints

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.core.pagination import Page, PageParamsDep
from app.core.storage import StorageDep
from app.db.session import SessionDep
from app.modules.browse import service
from app.modules.browse.schemas import MerchantCardOut, MerchantDetailOut, MerchantSort, SearchOut
from app.modules.merchants.models import MerchantCategory

router = APIRouter(tags=["browse"])


def utc_now() -> datetime:
    """The request's clock; tests override it to pin "now"."""
    return datetime.now(UTC)


NowDep = Annotated[datetime, Depends(utc_now)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
Lat = Annotated[float, Query(ge=-90, le=90, allow_inf_nan=False, examples=[8.5414])]
Lng = Annotated[float, Query(ge=-180, le=180, allow_inf_nan=False, examples=[39.2689])]
SearchText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@router.get("/merchants", response_model=Page[MerchantCardOut], responses=_errors(422))
async def list_merchants(
    session: SessionDep,
    storage: StorageDep,
    now: NowDep,
    page: PageParamsDep,
    lat: Lat,
    lng: Lng,
    category: MerchantCategory | None = None,
    q: Annotated[SearchText | None, Query()] = None,
    open_now: bool = False,
    sort: MerchantSort = MerchantSort.DISTANCE,
) -> Page[MerchantCardOut]:
    """Approved merchants within 15 km of lat/lng. No authentication.

    ``q`` matches merchant names, typos allowed. ``sort=rating`` puts unrated
    merchants last.
    """
    return await service.list_merchants(
        session,
        storage,
        page,
        now=now,
        latitude=lat,
        longitude=lng,
        category=category,
        q=q,
        open_now=open_now,
        sort=sort,
    )


@router.get(
    "/merchants/{id_or_slug}", response_model=MerchantDetailOut, responses=_errors(404, 422)
)
async def get_merchant(
    id_or_slug: str,
    session: SessionDep,
    storage: StorageDep,
    settings: SettingsDep,
    now: NowDep,
    lat: Lat | None = None,
    lng: Lng | None = None,
) -> MerchantDetailOut:
    """An approved merchant by id or slug, with its sections and available products.

    No authentication. ``distance_m`` is filled in when both lat and lng are sent.
    """
    return await service.get_merchant(
        session,
        storage,
        settings,
        id_or_slug,
        now=now,
        latitude=lat if lng is not None else None,
        longitude=lng if lat is not None else None,
    )


@router.get("/search", response_model=SearchOut, responses=_errors(422))
async def search(
    session: SessionDep,
    storage: StorageDep,
    settings: SettingsDep,
    now: NowDep,
    q: Annotated[SearchText, Query()],
    lat: Lat,
    lng: Lng,
) -> SearchOut:
    """Merchant and product names matching ``q`` within 15 km, typos allowed.

    No authentication. At most 20 merchants and 20 products, best match first.
    """
    return await service.search(
        session, storage, settings, q=q, now=now, latitude=lat, longitude=lng
    )
