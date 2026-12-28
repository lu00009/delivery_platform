"""Public browsing: merchants near a point, one merchant's menu, and search.

No authentication. Only approved merchants within ``SEARCH_RADIUS_M`` of the
customer are listed. ``is_open_now`` combines the merchant's opening hours,
read in Africa/Addis_Ababa local time, with the owner's manual open switch.

Products that require a prescription are left out of every public response
(SRS rule 13, restricted products) unless
``PUBLIC_PRESCRIPTION_PRODUCTS_ENABLED`` is true.
"""

import base64
import binascii
import json
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.pagination import Page, PageParams
from app.core.storage import Storage
from app.modules.browse import repository
from app.modules.browse.errors import InvalidCursor
from app.modules.browse.repository import LocalNow
from app.modules.browse.schemas import (
    MerchantCardOut,
    MerchantDetailOut,
    MerchantRefOut,
    MerchantSort,
    ProductDetailOut,
    ProductHitOut,
    ProductMerchantOut,
    ProductPageOut,
    PublicProductOut,
    PublicSectionOut,
    SearchOut,
)
from app.modules.catalog import service as catalog_service
from app.modules.catalog.errors import ProductNotFound
from app.modules.catalog.icons import IconKey
from app.modules.catalog.models import Product
from app.modules.catalog.schemas import OptionGroupOut
from app.modules.merchants import repository as merchants_repository
from app.modules.merchants.errors import MerchantNotFound
from app.modules.merchants.models import Merchant, MerchantCategory
from app.modules.merchants.schemas import HoursOut
from app.modules.uploads.thumbnails import thumbnail_url

SEARCH_RADIUS_M = 15_000
SEARCH_LIMIT_PER_GROUP = 20
LOCAL_TIMEZONE = ZoneInfo("Africa/Addis_Ababa")


def local_now(now: datetime) -> LocalNow:
    """``now`` (timezone-aware) as an Adama weekday and wall-clock time."""
    local = now.astimezone(LOCAL_TIMEZONE)
    return LocalNow(weekday=local.weekday(), time=local.time().replace(tzinfo=None))


def _url(storage: Storage, key: str | None) -> str | None:
    return storage.public_url(key) if key else None


def _rating(merchant: Merchant) -> float | None:
    return float(merchant.rating_avg) if merchant.rating_avg is not None else None


def _coordinates(merchant: Merchant) -> tuple[float, float]:
    # Listed merchants always have a location; the queries filter on it.
    if merchant.latitude is None or merchant.longitude is None:
        raise ValueError(f"listed merchant {merchant.id} has no location")
    return merchant.latitude, merchant.longitude


def _card_out(
    storage: Storage, merchant: Merchant, distance_m: float, is_open: bool
) -> MerchantCardOut:
    latitude, longitude = _coordinates(merchant)
    return MerchantCardOut(
        id=merchant.id,
        slug=merchant.slug,
        name=merchant.name,
        category=merchant.category,
        description=merchant.description,
        logo_url=thumbnail_url(storage, merchant.logo_key),
        cover_url=thumbnail_url(storage, merchant.cover_key),
        address_text=merchant.address_text,
        latitude=latitude,
        longitude=longitude,
        distance_m=round(distance_m),
        is_open_now=is_open,
        rating_avg=_rating(merchant),
        rating_count=merchant.rating_count,
        prep_time_default_min=merchant.prep_time_default_min,
    )


async def list_merchants(
    session: AsyncSession,
    storage: Storage,
    page: PageParams,
    *,
    now: datetime,
    latitude: float,
    longitude: float,
    category: MerchantCategory | None,
    q: str | None,
    open_now: bool,
    sort: MerchantSort,
) -> Page[MerchantCardOut]:
    if q:
        await repository.use_search_threshold(session)
    rows = await repository.list_merchants(
        session,
        latitude=latitude,
        longitude=longitude,
        radius_m=SEARCH_RADIUS_M,
        now=local_now(now),
        category=category,
        q=q,
        open_now=open_now,
        sort=sort,
        limit=page.fetch_limit,
        offset=page.offset,
    )
    return page.build([_card_out(storage, m, d, o) for m, d, o in rows])


def _parse_id(id_or_slug: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(id_or_slug)
    except ValueError:
        return None


# The merchant page loads this many products of its first section.
FIRST_PAGE_SIZE = 20
MAX_PRODUCT_PAGE_SIZE = 50


def encode_cursor(product: Product) -> str:
    raw = json.dumps([product.sort_order, product.name, product.id.hex], separators=(",", ":"))
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(cursor: str) -> repository.MenuPosition:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
        sort_order, name, product_id = json.loads(raw)
        if not isinstance(sort_order, int) or not isinstance(name, str):
            raise ValueError("bad cursor fields")
        return sort_order, name, uuid.UUID(hex=product_id)
    except (binascii.Error, ValueError, TypeError, AttributeError) as exc:
        raise InvalidCursor() from exc


async def _listed_merchant(
    session: AsyncSession,
    id_or_slug: str,
    now: datetime,
    latitude: float | None = None,
    longitude: float | None = None,
) -> tuple[Merchant, float | None, bool]:
    merchant_id = _parse_id(id_or_slug)
    row = await repository.get_listed_merchant(
        session,
        merchant_id=merchant_id,
        slug=None if merchant_id else id_or_slug,
        now=local_now(now),
        latitude=latitude,
        longitude=longitude,
    )
    if row is None:
        raise MerchantNotFound()
    merchant, distance_m, is_open = row
    return merchant, distance_m, is_open


async def _product_page(
    session: AsyncSession,
    storage: Storage,
    settings: Settings,
    merchant_id: uuid.UUID,
    *,
    section_id: uuid.UUID | None,
    after: repository.MenuPosition | None,
    limit: int,
) -> ProductPageOut:
    products = await repository.list_listed_products(
        session,
        merchant_id,
        include_prescription=settings.public_prescription_products_enabled,
        section_id=section_id,
        after=after,
        limit=limit + 1,  # one more tells whether a next page exists
    )
    page = products[:limit]
    groups = await catalog_service.load_option_groups(
        session, [p.id for p in page], available_options_only=True
    )
    icons = await catalog_service.load_product_icons(session, page)
    return ProductPageOut(
        items=[
            _public_product_out(storage, p, groups.get(p.id, []), icons[p.id].icon_key)
            for p in page
        ],
        next_cursor=encode_cursor(page[-1]) if len(products) > limit else None,
    )


async def get_merchant(
    session: AsyncSession,
    storage: Storage,
    settings: Settings,
    id_or_slug: str,
    *,
    now: datetime,
    latitude: float | None,
    longitude: float | None,
) -> MerchantDetailOut:
    """One listed merchant, its sections with product counts and the first section's first page.

    Any other merchant is 404 ``MERCHANT_NOT_FOUND``. The other sections'
    products come from ``list_products``.
    """
    merchant, distance_m, is_open = await _listed_merchant(
        session, id_or_slug, now, latitude, longitude
    )
    latitude, longitude = _coordinates(merchant)

    hours = await merchants_repository.list_hours(session, merchant.id)
    counts = await repository.listed_product_counts(
        session, merchant.id, include_prescription=settings.public_prescription_products_enabled
    )
    sections = [s for s in await repository.list_sections(session, merchant.id) if counts.get(s.id)]
    first_page = (
        await _product_page(
            session,
            storage,
            settings,
            merchant.id,
            section_id=sections[0].id,
            after=None,
            limit=FIRST_PAGE_SIZE,
        )
        if sections
        else None
    )

    return MerchantDetailOut(
        id=merchant.id,
        slug=merchant.slug,
        name=merchant.name,
        category=merchant.category,
        description=merchant.description,
        logo_url=thumbnail_url(storage, merchant.logo_key),
        cover_url=_url(storage, merchant.cover_key),
        address_text=merchant.address_text,
        latitude=latitude,
        longitude=longitude,
        distance_m=round(distance_m) if distance_m is not None else None,
        is_open_now=is_open,
        rating_avg=_rating(merchant),
        rating_count=merchant.rating_count,
        prep_time_default_min=merchant.prep_time_default_min,
        hours=[
            HoursOut(
                weekday=h.weekday, closed=h.is_closed, opens_at=h.opens_at, closes_at=h.closes_at
            )
            for h in hours
        ],
        sections=[
            PublicSectionOut(
                id=s.id,
                name=s.name,
                product_count=counts[s.id],
                products=first_page.items if first_page and i == 0 else [],
                next_cursor=first_page.next_cursor if first_page and i == 0 else None,
            )
            for i, s in enumerate(sections)
        ],
    )


async def list_products(
    session: AsyncSession,
    storage: Storage,
    settings: Settings,
    id_or_slug: str,
    *,
    now: datetime,
    section_id: uuid.UUID | None,
    cursor: str | None,
    limit: int,
) -> ProductPageOut:
    """A page of a listed merchant's menu (one section, or all), in menu order."""
    after = decode_cursor(cursor) if cursor else None
    merchant, _, _ = await _listed_merchant(session, id_or_slug, now)
    return await _product_page(
        session, storage, settings, merchant.id, section_id=section_id, after=after, limit=limit
    )


async def get_product(
    session: AsyncSession,
    storage: Storage,
    settings: Settings,
    product_id: uuid.UUID,
    *,
    now: datetime,
) -> ProductDetailOut:
    """A product customers can see, with its available options and its merchant.

    404 ``PRODUCT_NOT_FOUND`` for a product that is hidden, unavailable, out of
    stock, prescription-only (unless public), or of a merchant that is not listed.
    """
    row = await repository.get_listed_product(
        session,
        product_id,
        now=local_now(now),
        include_prescription=settings.public_prescription_products_enabled,
    )
    if row is None:
        raise ProductNotFound()
    product, merchant, is_open = row
    groups = await catalog_service.load_option_groups(
        session, [product.id], available_options_only=True
    )
    icons = await catalog_service.load_product_icons(session, [product])
    base = _public_product_out(
        storage, product, groups.get(product.id, []), icons[product.id].icon_key
    )
    return ProductDetailOut(
        **base.model_dump(),
        merchant=ProductMerchantOut(
            id=merchant.id,
            slug=merchant.slug,
            name=merchant.name,
            category=merchant.category,
            logo_url=thumbnail_url(storage, merchant.logo_key),
            is_open_now=is_open,
        ),
    )


def _public_product_out(
    storage: Storage, product: Product, groups: list[OptionGroupOut], icon_key: IconKey
) -> PublicProductOut:
    return PublicProductOut(
        id=product.id,
        section_id=product.section_id,
        platform_category_id=product.platform_category_id,
        name=product.name,
        description=product.description,
        price_santim=product.price_santim,
        image_urls=catalog_service.image_urls(storage, product.image_keys),
        thumbnail_url=catalog_service.first_thumbnail_url(storage, product.image_keys),
        icon_key=icon_key,
        requires_prescription=product.requires_prescription,
        option_groups=groups,
    )


async def search(
    session: AsyncSession,
    storage: Storage,
    settings: Settings,
    *,
    q: str,
    now: datetime,
    latitude: float,
    longitude: float,
) -> SearchOut:
    """Merchants and products whose names match ``q``, typos allowed; 20 of each at most."""
    await repository.use_search_threshold(session)
    local = local_now(now)
    merchants = await repository.search_merchants(
        session,
        q=q,
        latitude=latitude,
        longitude=longitude,
        radius_m=SEARCH_RADIUS_M,
        now=local,
        limit=SEARCH_LIMIT_PER_GROUP,
    )
    products = await repository.search_products(
        session,
        q=q,
        latitude=latitude,
        longitude=longitude,
        radius_m=SEARCH_RADIUS_M,
        now=local,
        include_prescription=settings.public_prescription_products_enabled,
        limit=SEARCH_LIMIT_PER_GROUP,
    )
    icons = await catalog_service.load_product_icons(session, [p for p, _, _, _ in products])
    return SearchOut(
        merchants=[_card_out(storage, m, d, o) for m, d, o in merchants],
        products=[
            ProductHitOut(
                id=p.id,
                name=p.name,
                description=p.description,
                price_santim=p.price_santim,
                image_urls=catalog_service.image_urls(storage, p.image_keys),
                thumbnail_url=catalog_service.first_thumbnail_url(storage, p.image_keys),
                icon_key=icons[p.id].icon_key,
                requires_prescription=p.requires_prescription,
                merchant=MerchantRefOut(
                    id=m.id, slug=m.slug, name=m.name, distance_m=round(d), is_open_now=o
                ),
            )
            for p, m, d, o in products
        ],
    )
