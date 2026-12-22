"""Queries for public browsing. Read-only.

Everything here applies the same visibility rules:

- a merchant is listed only when ``approved`` (a suspended merchant has its
  own status) and has a location;
- a product only when active, available, in stock and, unless prescriptions
  are enabled, not prescription-only.
"""

import uuid
from dataclasses import dataclass
from datetime import time
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import ColumnElement, Row, and_, cast, exists, func, literal, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.modules.addresses.models import WGS84_SRID
from app.modules.browse.schemas import MerchantSort
from app.modules.catalog.models import MenuSection, Product
from app.modules.merchants.models import (
    Merchant,
    MerchantCategory,
    MerchantHours,
    MerchantStatus,
)
from app.modules.merchants.repository import category_enabled

# pg_trgm word similarity a query needs to match a name. One-letter typos score
# around 0.6 ("burgr" vs "Classic Beef Burger" 0.67, "piza" vs "Margherita
# Pizza" exactly 0.6), so the default threshold (0.6) is too tight; unrelated
# words stay well below 0.5 ("bread" vs "Burger bun" 0.17).
WORD_SIMILARITY_THRESHOLD = 0.5


@dataclass(frozen=True)
class LocalNow:
    """The current wall-clock time in Africa/Addis_Ababa."""

    weekday: int  # 0 = Monday ... 6 = Sunday, as in merchant_hours
    time: time

    @property
    def previous_weekday(self) -> int:
        return (self.weekday - 1) % 7


def origin(latitude: float, longitude: float) -> ColumnElement[Any]:
    return cast(
        func.ST_SetSRID(func.ST_MakePoint(longitude, latitude), WGS84_SRID),
        Geography(geometry_type="POINT", srid=WGS84_SRID),
    )


def is_open_now(now: LocalNow) -> ColumnElement[bool]:
    """The merchant's manual switch is on and today's hours cover ``now``.

    Hours whose ``closes_at`` is before ``opens_at`` run past midnight, so
    yesterday's row can still be open in the early morning.
    """
    hours = aliased(MerchantHours)
    t = literal(now.time, hours.opens_at.type)
    today = and_(
        hours.weekday == now.weekday,
        or_(
            and_(hours.opens_at < hours.closes_at, hours.opens_at <= t, t < hours.closes_at),
            and_(hours.opens_at > hours.closes_at, hours.opens_at <= t),
        ),
    )
    after_midnight = and_(
        hours.weekday == now.previous_weekday,
        hours.opens_at > hours.closes_at,
        t < hours.closes_at,
    )
    by_hours = exists().where(
        hours.merchant_id == Merchant.id,
        hours.is_closed.is_(False),
        or_(today, after_midnight),
    )
    return and_(Merchant.is_open.is_(True), by_hours)


def _merchant_listed() -> ColumnElement[bool]:
    return and_(
        Merchant.status == MerchantStatus.APPROVED,
        Merchant.location.is_not(None),
        # An admin can switch a whole category (e.g. pharmacy) off.
        category_enabled(),
    )


def product_listed(*, include_prescription: bool) -> ColumnElement[bool]:
    conditions = [
        Product.is_active.is_(True),
        Product.is_available.is_(True),
        or_(Product.stock_qty.is_(None), Product.stock_qty > 0),
    ]
    if not include_prescription:
        conditions.append(Product.requires_prescription.is_(False))
    return and_(*conditions)


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _name_matches(column: Any, q: str) -> ColumnElement[bool]:
    """Substring match, or a pg_trgm word-similarity match for typos (``q <% name``)."""
    return or_(
        column.ilike(f"%{_escape_like(q)}%", escape="\\"),
        literal(q).op("<%")(column),
    )


def _name_score(column: Any, q: str) -> ColumnElement[float]:
    return func.word_similarity(q, column)


async def use_search_threshold(session: AsyncSession) -> None:
    """Set the ``<%`` threshold for the rest of this transaction."""
    await session.execute(
        select(
            func.set_config(
                "pg_trgm.word_similarity_threshold", str(WORD_SIMILARITY_THRESHOLD), True
            )
        )
    )


async def list_merchants(
    session: AsyncSession,
    *,
    latitude: float,
    longitude: float,
    radius_m: int,
    now: LocalNow,
    category: MerchantCategory | None,
    q: str | None,
    open_now: bool,
    sort: MerchantSort,
    limit: int,
    offset: int,
) -> list[Row[Merchant, float, bool]]:
    """(merchant, distance in metres, open now) within ``radius_m``."""
    here = origin(latitude, longitude)
    distance = func.ST_Distance(Merchant.location, here)
    open_expr = is_open_now(now)
    statement = select(
        Merchant, distance.label("distance_m"), open_expr.label("is_open_now")
    ).where(_merchant_listed(), func.ST_DWithin(Merchant.location, here, radius_m))
    if category is not None:
        statement = statement.where(Merchant.category == category)
    if open_now:
        statement = statement.where(open_expr)
    if q:
        statement = statement.where(_name_matches(Merchant.name, q))
    if sort is MerchantSort.RATING:
        statement = statement.order_by(
            Merchant.rating_avg.desc().nulls_last(),
            Merchant.rating_count.desc(),
            distance,
            Merchant.id,
        )
    else:
        statement = statement.order_by(distance, Merchant.id)
    result = await session.execute(statement.limit(limit).offset(offset))
    return list(result.all())


async def search_merchants(
    session: AsyncSession,
    *,
    q: str,
    latitude: float,
    longitude: float,
    radius_m: int,
    now: LocalNow,
    limit: int,
) -> list[Row[Merchant, float, bool]]:
    here = origin(latitude, longitude)
    distance = func.ST_Distance(Merchant.location, here)
    statement = (
        select(Merchant, distance.label("distance_m"), is_open_now(now).label("is_open_now"))
        .where(
            _merchant_listed(),
            func.ST_DWithin(Merchant.location, here, radius_m),
            _name_matches(Merchant.name, q),
        )
        .order_by(_name_score(Merchant.name, q).desc(), distance, Merchant.id)
        .limit(limit)
    )
    result = await session.execute(statement)
    return list(result.all())


async def search_products(
    session: AsyncSession,
    *,
    q: str,
    latitude: float,
    longitude: float,
    radius_m: int,
    now: LocalNow,
    include_prescription: bool,
    limit: int,
) -> list[Row[Product, Merchant, float, bool]]:
    here = origin(latitude, longitude)
    distance = func.ST_Distance(Merchant.location, here)
    text_match = or_(
        _name_matches(Product.name, q),
        Product.search_vector.op("@@")(func.plainto_tsquery("simple", q)),
    )
    statement = (
        select(
            Product, Merchant, distance.label("distance_m"), is_open_now(now).label("is_open_now")
        )
        .join(Merchant, Merchant.id == Product.merchant_id)
        .where(
            _merchant_listed(),
            func.ST_DWithin(Merchant.location, here, radius_m),
            product_listed(include_prescription=include_prescription),
            text_match,
        )
        .order_by(_name_score(Product.name, q).desc(), distance, Product.id)
        .limit(limit)
    )
    result = await session.execute(statement)
    return list(result.all())


async def get_listed_merchant(
    session: AsyncSession,
    *,
    merchant_id: uuid.UUID | None,
    slug: str | None,
    now: LocalNow,
    latitude: float | None,
    longitude: float | None,
) -> Row[Merchant, float | None, bool] | None:
    distance: ColumnElement[Any] = (
        func.ST_Distance(Merchant.location, origin(latitude, longitude))
        if latitude is not None and longitude is not None
        else literal(None)
    )
    statement = select(
        Merchant, distance.label("distance_m"), is_open_now(now).label("is_open_now")
    ).where(_merchant_listed())
    if merchant_id is not None:
        statement = statement.where(Merchant.id == merchant_id)
    else:
        statement = statement.where(Merchant.slug == slug)
    result = await session.execute(statement)
    return result.first()


async def get_listed_product(
    session: AsyncSession, product_id: uuid.UUID, *, now: LocalNow, include_prescription: bool
) -> Row[Product, Merchant, bool] | None:
    """A product customers can see, of a listed merchant, with the merchant's open state."""
    statement = (
        select(Product, Merchant, is_open_now(now).label("is_open_now"))
        .join(Merchant, Merchant.id == Product.merchant_id)
        .where(
            Product.id == product_id,
            _merchant_listed(),
            product_listed(include_prescription=include_prescription),
        )
    )
    result = await session.execute(statement)
    return result.first()


async def list_sections(session: AsyncSession, merchant_id: uuid.UUID) -> list[MenuSection]:
    result = await session.scalars(
        select(MenuSection)
        .where(MenuSection.merchant_id == merchant_id)
        .order_by(MenuSection.sort_order, MenuSection.created_at, MenuSection.id)
    )
    return list(result)


async def listed_product_counts(
    session: AsyncSession, merchant_id: uuid.UUID, *, include_prescription: bool
) -> dict[uuid.UUID, int]:
    """Products customers can see, per section of the merchant."""
    result = await session.execute(
        select(Product.section_id, func.count())
        .where(
            Product.merchant_id == merchant_id,
            product_listed(include_prescription=include_prescription),
        )
        .group_by(Product.section_id)
    )
    return {section_id: count for section_id, count in result.tuples()}


MenuPosition = tuple[int, str, uuid.UUID]


async def list_listed_products(
    session: AsyncSession,
    merchant_id: uuid.UUID,
    *,
    include_prescription: bool,
    section_id: uuid.UUID | None,
    after: MenuPosition | None,
    limit: int,
) -> list[Product]:
    """One page of the menu in a stable order: sort_order, name, id; after ``after``."""
    statement = select(Product).where(
        Product.merchant_id == merchant_id,
        product_listed(include_prescription=include_prescription),
    )
    if section_id is not None:
        statement = statement.where(Product.section_id == section_id)
    if after is not None:
        statement = statement.where(tuple_(Product.sort_order, Product.name, Product.id) > after)
    result = await session.scalars(
        statement.order_by(Product.sort_order, Product.name, Product.id).limit(limit)
    )
    return list(result)
