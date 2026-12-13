import uuid

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.couriers.models import (
    Courier,
    CourierDocument,
    CourierDocumentStatus,
    CourierStatus,
)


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


async def list_all(
    session: AsyncSession, *, status: CourierStatus | None, limit: int, offset: int
) -> list[Courier]:
    statement = select(Courier).order_by(Courier.updated_at, Courier.id)
    if status is not None:
        statement = statement.where(Courier.status == status)
    return list(await session.scalars(statement.limit(limit).offset(offset)))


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
