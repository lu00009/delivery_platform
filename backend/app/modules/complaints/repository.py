import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.complaints.models import (
    Complaint,
    ComplaintCategory,
    ComplaintEvent,
    ComplaintStatus,
)
from app.modules.orders.models import Order
from app.modules.users.models import User


async def add(session: AsyncSession, complaint: Complaint) -> Complaint:
    session.add(complaint)
    await session.flush()
    return complaint


async def add_event(session: AsyncSession, event: ComplaintEvent) -> ComplaintEvent:
    session.add(event)
    await session.flush()
    return event


async def save(session: AsyncSession) -> None:
    await session.flush()


async def get(session: AsyncSession, complaint_id: uuid.UUID) -> Complaint | None:
    complaint: Complaint | None = await session.get(Complaint, complaint_id)
    return complaint


async def get_for_creator(
    session: AsyncSession, complaint_id: uuid.UUID, user_id: uuid.UUID
) -> Complaint | None:
    complaint: Complaint | None = await session.scalar(
        select(Complaint).where(
            Complaint.id == complaint_id, Complaint.created_by_user_id == user_id
        )
    )
    return complaint


async def lock(session: AsyncSession, complaint_id: uuid.UUID) -> Complaint | None:
    complaint: Complaint | None = await session.scalar(
        select(Complaint)
        .where(Complaint.id == complaint_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return complaint


async def events_of(session: AsyncSession, complaint_id: uuid.UUID) -> list[ComplaintEvent]:
    result = await session.scalars(
        select(ComplaintEvent)
        .where(ComplaintEvent.complaint_id == complaint_id)
        .order_by(ComplaintEvent.created_at, ComplaintEvent.id)
    )
    return list(result)


async def list_for_creator(
    session: AsyncSession, user_id: uuid.UUID, *, limit: int, offset: int
) -> list[Complaint]:
    result = await session.scalars(
        select(Complaint)
        .where(Complaint.created_by_user_id == user_id)
        .order_by(Complaint.created_at.desc(), Complaint.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result)


async def list_all(
    session: AsyncSession,
    *,
    status: ComplaintStatus | None,
    assigned_admin_id: uuid.UUID | None,
    category: ComplaintCategory | None = None,
    order_id: uuid.UUID | None = None,
    unassigned: bool = False,
    limit: int,
    offset: int,
) -> list[Complaint]:
    statement = select(Complaint)
    if status is not None:
        statement = statement.where(Complaint.status == status)
    if assigned_admin_id is not None:
        statement = statement.where(Complaint.assigned_admin_id == assigned_admin_id)
    if unassigned:
        statement = statement.where(Complaint.assigned_admin_id.is_(None))
    if category is not None:
        statement = statement.where(Complaint.category == category)
    if order_id is not None:
        statement = statement.where(Complaint.order_id == order_id)
    result = await session.scalars(
        statement.order_by(Complaint.created_at.desc(), Complaint.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result)


async def get_order(session: AsyncSession, order_id: uuid.UUID) -> Order | None:
    order: Order | None = await session.get(Order, order_id)
    return order


async def get_user(session: AsyncSession, user_id: uuid.UUID) -> User | None:
    user: User | None = await session.get(User, user_id)
    return user
