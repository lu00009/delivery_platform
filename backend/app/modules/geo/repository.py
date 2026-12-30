import uuid
from dataclasses import dataclass
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import (
    ColumnElement,
    Float,
    Row,
    Select,
    cast,
    exists,
    func,
    literal,
    or_,
    select,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.addresses.models import Address
from app.modules.geo.models import WGS84_SRID, Landmark, LandmarkCategory
from app.modules.orders.models import Order
from app.modules.parcels.models import ParcelOrder
from app.modules.zones.models import DeliveryZone

# pg_trgm word similarity a query needs to match. "adama univrsity" scores 0.74
# on "Adama University" and 0.47 on "Adama Science and Technology University",
# but 0.38 on "Adama Bus Station".
WORD_SIMILARITY_THRESHOLD = 0.45


@dataclass(frozen=True)
class OwnPlace:
    address_text: str
    landmark: str | None
    latitude: float
    longitude: float


def _here(latitude: float, longitude: float) -> ColumnElement[Any]:
    return cast(
        func.ST_SetSRID(func.ST_MakePoint(longitude, latitude), WGS84_SRID),
        Geography(geometry_type="POINT", srid=WGS84_SRID),
    )


def _matches(column: Any, q: str) -> ColumnElement[bool]:
    """Substring match, or a pg_trgm word-similarity match for typos (``q <% column``)."""
    return or_(column.icontains(q, autoescape=True), literal(q).op("<%")(column))


async def use_search_threshold(session: AsyncSession) -> None:
    """Set the ``<%`` threshold for the rest of this transaction."""
    await session.execute(
        select(
            func.set_config(
                "pg_trgm.word_similarity_threshold", str(WORD_SIMILARITY_THRESHOLD), True
            )
        )
    )


async def release_connection(session: AsyncSession) -> None:
    """End the (read-only) transaction, so no connection is held during a slow call."""
    await session.commit()


# ---------------------------------------------------------------------------
# Search


async def search_landmarks(
    session: AsyncSession, q: str, *, latitude: float, longitude: float, limit: int
) -> list[Row[Landmark, bool, str | None]]:
    """(landmark, in an active zone, zone name): served ones first, then best match, then nearest.

    ``use_search_threshold`` must have run in this transaction.
    """
    covering = (
        select(DeliveryZone.name)
        .where(
            DeliveryZone.is_active.is_(True),
            func.ST_Covers(DeliveryZone.polygon, Landmark.location),
        )
        .order_by(func.ST_Area(DeliveryZone.polygon), DeliveryZone.name)
        .limit(1)
        .correlate(Landmark)
        .scalar_subquery()
    )
    in_zone = covering.is_not(None)
    result = await session.execute(
        select(Landmark, in_zone, covering)
        .where(Landmark.is_active.is_(True), _matches(Landmark.search_text, q))
        .order_by(
            in_zone.desc(),
            func.word_similarity(q, Landmark.search_text).desc(),
            func.ST_Distance(Landmark.location, _here(latitude, longitude)),
            Landmark.id,
        )
        .limit(limit)
    )
    return list(result.all())


async def search_saved_addresses(
    session: AsyncSession, user_id: uuid.UUID, q: str
) -> list[OwnPlace]:
    result = await session.scalars(
        select(Address)
        .where(
            Address.user_id == user_id,
            or_(_matches(Address.address_text, q), _matches(Address.landmark, q)),
        )
        .order_by(Address.is_default.desc(), Address.created_at.desc(), Address.id)
    )
    return [OwnPlace(a.address_text, a.landmark, a.latitude, a.longitude) for a in result]


async def search_recent_dropoffs(
    session: AsyncSession, user_id: uuid.UUID, q: str, *, limit: int
) -> list[OwnPlace]:
    """Where the user's latest orders and parcels went, newest first; may repeat a place."""

    def latest(
        address_text: Any, landmark: Any, location: Any, owner: Any, created_at: Any
    ) -> Select[Any]:
        return (
            select(
                address_text.label("address_text"),
                landmark.label("landmark"),
                func.ST_Y(func.geometry(location), type_=Float).label("latitude"),
                func.ST_X(func.geometry(location), type_=Float).label("longitude"),
                created_at.label("created_at"),
            )
            .where(owner == user_id, or_(_matches(address_text, q), _matches(landmark, q)))
            .order_by(created_at.desc())
            .limit(limit)
        )

    places = (
        latest(
            Order.delivery_address_text,
            Order.delivery_landmark,
            Order.delivery_location,
            Order.customer_id,
            Order.created_at,
        )
        .union_all(
            latest(
                ParcelOrder.dropoff_address_text,
                ParcelOrder.dropoff_landmark,
                ParcelOrder.dropoff_location,
                ParcelOrder.sender_user_id,
                ParcelOrder.created_at,
            )
        )
        .subquery()
    )
    rows = await session.execute(select(places).order_by(places.c.created_at.desc()).limit(limit))
    return [OwnPlace(r.address_text, r.landmark, r.latitude, r.longitude) for r in rows]


# ---------------------------------------------------------------------------
# Reverse


async def nearest_landmark(
    session: AsyncSession, latitude: float, longitude: float, *, within_m: int
) -> tuple[Landmark, float] | None:
    """The closest active landmark and its distance in metres."""
    here = _here(latitude, longitude)
    distance = func.ST_Distance(Landmark.location, here)
    row = (
        await session.execute(
            select(Landmark, distance)
            .where(Landmark.is_active.is_(True), func.ST_DWithin(Landmark.location, here, within_m))
            .order_by(distance, Landmark.id)
            .limit(1)
        )
    ).one_or_none()
    return None if row is None else (row[0], float(row[1]))


# ---------------------------------------------------------------------------
# Admin


async def list_landmarks(
    session: AsyncSession,
    *,
    q: str | None,
    category: LandmarkCategory | None,
    is_active: bool | None,
    needs_verification: bool | None,
    limit: int,
    offset: int,
) -> list[Landmark]:
    statement = select(Landmark)
    if q is not None:
        statement = statement.where(_matches(Landmark.search_text, q))
    if category is not None:
        statement = statement.where(Landmark.category == category)
    if is_active is not None:
        statement = statement.where(Landmark.is_active.is_(is_active))
    if needs_verification is not None:
        statement = statement.where(Landmark.needs_verification.is_(needs_verification))
    result = await session.scalars(
        statement.order_by(Landmark.name_en, Landmark.id).limit(limit).offset(offset)
    )
    return list(result)


async def get(
    session: AsyncSession, landmark_id: uuid.UUID, *, for_update: bool = False
) -> Landmark | None:
    statement = select(Landmark).where(Landmark.id == landmark_id)
    if for_update:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    landmark: Landmark | None = await session.scalar(statement)
    return landmark


async def any_landmark(session: AsyncSession) -> bool:
    return bool(await session.scalar(select(exists().select_from(Landmark))))


async def save(session: AsyncSession, landmark: Landmark) -> Landmark:
    """Insert or update, keeping ``search_text`` equal to the names and aliases."""
    names = [landmark.name_en, landmark.name_am, landmark.name_om, *landmark.aliases]
    landmark.search_text = "\n".join(dict.fromkeys(name for name in names if name))
    session.add(landmark)
    await session.flush()
    await session.refresh(landmark)  # loads the computed latitude / longitude
    return landmark
