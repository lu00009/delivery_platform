import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import ColumnElement, cast, exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from app.modules.addresses.models import WGS84_SRID
from app.modules.couriers.models import Courier, VehicleType
from app.modules.dispatch.models import DeliveryOffer
from app.modules.parcels import attention
from app.modules.parcels.models import (
    ParcelAttention,
    ParcelEvent,
    ParcelIssue,
    ParcelOrder,
    ParcelSize,
    ParcelStatus,
    ParcelStatusHistory,
    ParcelWait,
)
from app.modules.users.models import User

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


def searching_since() -> ColumnElement[datetime]:
    """When the parcel last moved to ``searching_courier`` (a correlated subquery)."""
    return (
        select(func.max(ParcelStatusHistory.created_at))
        .where(
            ParcelStatusHistory.parcel_id == ParcelOrder.id,
            ParcelStatusHistory.to_status == ParcelStatus.SEARCHING_COURIER,
        )
        .correlate(ParcelOrder)
        .scalar_subquery()
    )


async def searching_since_of(session: AsyncSession, parcel_id: uuid.UUID) -> datetime | None:
    found: datetime | None = await session.scalar(
        select(func.max(ParcelStatusHistory.created_at)).where(
            ParcelStatusHistory.parcel_id == parcel_id,
            ParcelStatusHistory.to_status == ParcelStatus.SEARCHING_COURIER,
        )
    )
    return found


async def list_for_admin(
    session: AsyncSession,
    *,
    status: ParcelStatus | None,
    size: ParcelSize | None,
    sender_user_id: uuid.UUID | None,
    short_code: str | None,
    created_from: datetime | None,
    created_before: datetime | None,
    courier_id: uuid.UUID | None = None,
    needs_attention: bool = False,
    attention_kind: ParcelAttention | None = None,
    now: datetime | None = None,
    limit: int,
    offset: int,
) -> list[tuple[ParcelOrder, datetime | None]]:
    """Newest first; with ``needs_attention`` (or a kind), oldest attention first."""
    since = searching_since()
    statement = select(ParcelOrder, since.label("searching_since"))
    queue = needs_attention or attention_kind is not None
    if queue:
        if now is None:
            raise ValueError("the attention queue needs now")
        statement = statement.where(
            attention.kind_filter(attention_kind, since, now)
            if attention_kind is not None
            else attention.needs_attention_filter(since, now)
        )
    if courier_id is not None:
        statement = statement.where(ParcelOrder.courier_id == courier_id)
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
    order = (
        (func.coalesce(ParcelOrder.needs_attention_at, since), ParcelOrder.id)
        if queue
        else (ParcelOrder.created_at.desc(), ParcelOrder.id.desc())
    )
    rows = await session.execute(statement.order_by(*order).limit(limit).offset(offset))
    return [(row[0], row[1]) for row in rows]


# ---------------------------------------------------------------------------
# The flow: locks, events, dispatch, waits, issues

# A parcel in one of these is finished: no courier works on it any more.
FINAL_STATUSES = frozenset(
    {
        ParcelStatus.DELIVERED,
        ParcelStatus.RETURNED,
        ParcelStatus.REFUSED_AT_PICKUP,
        ParcelStatus.CANCELLED,
        ParcelStatus.FAILED,
    }
)


async def save(session: AsyncSession) -> None:
    await session.flush()


async def get(session: AsyncSession, parcel_id: uuid.UUID) -> ParcelOrder | None:
    parcel: ParcelOrder | None = await session.scalar(
        select(ParcelOrder)
        .where(ParcelOrder.id == parcel_id)
        .execution_options(populate_existing=True)
    )
    return parcel


async def get_many(
    session: AsyncSession, parcel_ids: set[uuid.UUID]
) -> dict[uuid.UUID, ParcelOrder]:
    if not parcel_ids:
        return {}
    result = await session.scalars(select(ParcelOrder).where(ParcelOrder.id.in_(parcel_ids)))
    return {p.id: p for p in result}


async def lock(session: AsyncSession, parcel_id: uuid.UUID) -> ParcelOrder | None:
    """The parcel, locked (``SELECT ... FOR UPDATE``) and fresh, until the transaction ends."""
    parcel: ParcelOrder | None = await session.scalar(
        select(ParcelOrder)
        .where(ParcelOrder.id == parcel_id)
        .with_for_update(of=ParcelOrder)
        .execution_options(populate_existing=True)
    )
    return parcel


async def get_by_tracking_token(session: AsyncSession, token: str) -> ParcelOrder | None:
    parcel: ParcelOrder | None = await session.scalar(
        select(ParcelOrder).where(ParcelOrder.tracking_token == token)
    )
    return parcel


async def add_event(session: AsyncSession, event: ParcelEvent) -> None:
    session.add(event)
    await session.flush()


async def lock_unprocessed_events(session: AsyncSession, limit: int) -> list[ParcelEvent]:
    """Unprocessed events, oldest first, locked; rows another relay holds are skipped."""
    result = await session.scalars(
        select(ParcelEvent)
        .where(ParcelEvent.processed_at.is_(None))
        .order_by(ParcelEvent.id)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    return list(result)


def still_searching() -> ColumnElement[bool]:
    """The offer's parcel still needs a courier (correlated to ``delivery_offers``)."""
    return exists().where(
        ParcelOrder.id == DeliveryOffer.parcel_id,
        ParcelOrder.status == ParcelStatus.SEARCHING_COURIER,
        ParcelOrder.courier_id.is_(None),
    )


async def searching_ids(session: AsyncSession, limit: int) -> list[uuid.UUID]:
    result = await session.scalars(
        select(ParcelOrder.id)
        .where(
            ParcelOrder.status == ParcelStatus.SEARCHING_COURIER,
            ParcelOrder.courier_id.is_(None),
        )
        .order_by(ParcelOrder.id)
        .limit(limit)
    )
    return list(result)


def has_active_parcel(
    courier_id: uuid.UUID | InstrumentedAttribute[uuid.UUID],
) -> ColumnElement[bool]:
    """The courier carries a parcel that is not finished."""
    return exists().where(
        ParcelOrder.courier_id == courier_id, ParcelOrder.status.not_in(FINAL_STATUSES)
    )


async def active_parcel_id(session: AsyncSession, courier_id: uuid.UUID) -> uuid.UUID | None:
    parcel_id: uuid.UUID | None = await session.scalar(
        select(ParcelOrder.id)
        .where(ParcelOrder.courier_id == courier_id, ParcelOrder.status.not_in(FINAL_STATUSES))
        .order_by(ParcelOrder.id)
        .limit(1)
    )
    return parcel_id


async def stale_unpaid_ids(
    session: AsyncSession, created_before: datetime, limit: int
) -> list[uuid.UUID]:
    """Parcels still ``pending_payment`` created before the cutoff, oldest first."""
    result = await session.scalars(
        select(ParcelOrder.id)
        .where(
            ParcelOrder.status == ParcelStatus.PENDING_PAYMENT,
            ParcelOrder.created_at < created_before,
        )
        .order_by(ParcelOrder.created_at)
        .limit(limit)
    )
    return list(result)


async def add_wait(session: AsyncSession, wait: ParcelWait) -> None:
    session.add(wait)
    await session.flush()


async def current_wait(session: AsyncSession, parcel_id: uuid.UUID) -> ParcelWait | None:
    """The parcel's open wait, unlocked (for reading)."""
    wait: ParcelWait | None = await session.scalar(
        select(ParcelWait)
        .where(ParcelWait.parcel_id == parcel_id, ParcelWait.ended_at.is_(None))
        .order_by(ParcelWait.id.desc())
        .limit(1)
    )
    return wait


async def open_wait(session: AsyncSession, parcel_id: uuid.UUID) -> ParcelWait | None:
    wait: ParcelWait | None = await session.scalar(
        select(ParcelWait)
        .where(ParcelWait.parcel_id == parcel_id, ParcelWait.ended_at.is_(None))
        .order_by(ParcelWait.id.desc())
        .limit(1)
        .with_for_update()
    )
    return wait


async def list_waits(session: AsyncSession, parcel_id: uuid.UUID) -> list[ParcelWait]:
    result = await session.scalars(
        select(ParcelWait).where(ParcelWait.parcel_id == parcel_id).order_by(ParcelWait.id)
    )
    return list(result)


async def add_issue(session: AsyncSession, issue: ParcelIssue) -> ParcelIssue:
    session.add(issue)
    await session.flush()
    return issue


async def list_issues(session: AsyncSession, parcel_id: uuid.UUID) -> list[ParcelIssue]:
    result = await session.scalars(
        select(ParcelIssue).where(ParcelIssue.parcel_id == parcel_id).order_by(ParcelIssue.id)
    )
    return list(result)


async def coordinates(
    session: AsyncSession, parcel_id: uuid.UUID
) -> tuple[float, float, float, float]:
    """(pickup lat, pickup lng, dropoff lat, dropoff lng), read fresh."""
    row = (
        await session.execute(
            select(
                ParcelOrder.pickup_latitude,
                ParcelOrder.pickup_longitude,
                ParcelOrder.dropoff_latitude,
                ParcelOrder.dropoff_longitude,
            ).where(ParcelOrder.id == parcel_id)
        )
    ).one()
    return float(row[0]), float(row[1]), float(row[2]), float(row[3])


@dataclass(frozen=True)
class CourierContact:
    id: uuid.UUID
    full_name: str
    phone: str | None
    vehicle_type: VehicleType


async def courier_contact(session: AsyncSession, courier_id: uuid.UUID) -> CourierContact | None:
    row = (
        await session.execute(
            select(Courier.id, Courier.full_name, User.phone, Courier.vehicle_type)
            .join(User, User.id == Courier.user_id)
            .where(Courier.id == courier_id)
        )
    ).first()
    if row is None:
        return None
    return CourierContact(id=row[0], full_name=row[1], phone=row[2], vehicle_type=row[3])
