import uuid
from enum import StrEnum
from typing import Any

from sqlalchemy import UnaryExpression, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.couriers.models import (
    Courier,
    CourierDocument,
    CourierDocumentStatus,
    CourierStatus,
    VehicleType,
)
from app.modules.users.models import User


async def add(session: AsyncSession, courier: Courier) -> Courier:
    session.add(courier)
    await session.flush()
    return courier


async def save(session: AsyncSession, courier: Courier) -> Courier:
    await session.flush()
    return courier


async def get(
    session: AsyncSession, courier_id: uuid.UUID, *, for_update: bool = False
) -> Courier | None:
    statement = select(Courier).where(Courier.id == courier_id)
    if for_update:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    return await session.scalar(statement)


async def get_by_user(
    session: AsyncSession, user_id: uuid.UUID, *, for_update: bool = False
) -> Courier | None:
    statement = select(Courier).where(Courier.user_id == user_id)
    if for_update:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    return await session.scalar(statement)


class CourierSort(StrEnum):
    UPDATED_AT = "updated_at"
    UPDATED_AT_DESC = "-updated_at"
    CREATED_AT = "created_at"
    CREATED_AT_DESC = "-created_at"
    NAME = "full_name"
    NAME_DESC = "-full_name"


_COURIER_ORDER: dict[CourierSort, tuple[UnaryExpression[Any], ...]] = {
    CourierSort.UPDATED_AT: (Courier.updated_at.asc(), Courier.id.asc()),
    CourierSort.UPDATED_AT_DESC: (Courier.updated_at.desc(), Courier.id.desc()),
    CourierSort.CREATED_AT: (Courier.created_at.asc(), Courier.id.asc()),
    CourierSort.CREATED_AT_DESC: (Courier.created_at.desc(), Courier.id.desc()),
    CourierSort.NAME: (Courier.full_name.asc(), Courier.id.asc()),
    CourierSort.NAME_DESC: (Courier.full_name.desc(), Courier.id.desc()),
}


async def list_all(
    session: AsyncSession,
    *,
    status: CourierStatus | None,
    vehicle_type: VehicleType | None = None,
    is_online: bool | None = None,
    q: str | None = None,
    sort: CourierSort = CourierSort.UPDATED_AT,
    limit: int,
    offset: int,
) -> list[tuple[Courier, str | None]]:
    """Couriers with their user's phone; ``q`` matches part of the name, plate or phone."""
    statement = (
        select(Courier, User.phone)
        .join(User, User.id == Courier.user_id)
        .order_by(*_COURIER_ORDER[sort])
    )
    if status is not None:
        statement = statement.where(Courier.status == status)
    if vehicle_type is not None:
        statement = statement.where(Courier.vehicle_type == vehicle_type)
    if is_online is not None:
        statement = statement.where(Courier.is_online.is_(is_online))
    if q:
        statement = statement.where(
            or_(
                Courier.full_name.icontains(q, autoescape=True),
                Courier.plate_number.icontains(q, autoescape=True),
                User.phone.contains(q, autoescape=True),
            )
        )
    result = await session.execute(statement.limit(limit).offset(offset))
    return [(courier, phone) for courier, phone in result]


async def get_user_phone(session: AsyncSession, user_id: uuid.UUID) -> str | None:
    return await session.scalar(select(User.phone).where(User.id == user_id))


async def list_documents(session: AsyncSession, courier_id: uuid.UUID) -> list[CourierDocument]:
    result = await session.scalars(
        select(CourierDocument)
        .where(CourierDocument.courier_id == courier_id)
        .order_by(CourierDocument.created_at, CourierDocument.id)
    )
    return list(result)


async def document_key_exists(session: AsyncSession, object_key: str) -> bool:
    found = await session.scalar(
        select(CourierDocument.id).where(CourierDocument.object_key == object_key)
    )
    return found is not None


async def add_document(session: AsyncSession, document: CourierDocument) -> CourierDocument:
    session.add(document)
    await session.flush()
    return document


async def verify_pending_documents(session: AsyncSession, courier_id: uuid.UUID) -> None:
    await session.execute(
        update(CourierDocument)
        .where(
            CourierDocument.courier_id == courier_id,
            CourierDocument.status == CourierDocumentStatus.PENDING,
        )
        .values(status=CourierDocumentStatus.VERIFIED)
        .execution_options(synchronize_session="fetch")
    )


async def adjust_order_count(session: AsyncSession, courier_id: uuid.UUID, delta: int) -> None:
    """Add ``delta`` to ``current_order_count`` (never below 0) in one UPDATE."""
    await session.execute(
        update(Courier)
        .where(Courier.id == courier_id)
        .values(current_order_count=func.greatest(Courier.current_order_count + delta, 0))
        .execution_options(synchronize_session="fetch")
    )
