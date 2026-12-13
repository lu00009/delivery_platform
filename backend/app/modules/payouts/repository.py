import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.payouts.models import Payout, PayoutPartyType, PayoutStatus


async def add(session: AsyncSession, payout: Payout) -> Payout:
    session.add(payout)
    await session.flush()
    return payout


async def save(session: AsyncSession) -> None:
    await session.flush()


async def get(session: AsyncSession, payout_id: uuid.UUID) -> Payout | None:
    payout: Payout | None = await session.get(Payout, payout_id)
    return payout


async def lock(session: AsyncSession, payout_id: uuid.UUID) -> Payout | None:
    payout: Payout | None = await session.scalar(
        select(Payout)
        .where(Payout.id == payout_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return payout


async def requested_total(
    session: AsyncSession, party_type: PayoutPartyType, party_id: uuid.UUID
) -> int:
    """The amount of the party's payouts still ``requested``: reserved, not yet paid."""
    total = await session.scalar(
        select(func.coalesce(func.sum(Payout.amount_santim), 0)).where(
            Payout.party_type == party_type,
            Payout.party_id == party_id,
            Payout.status == PayoutStatus.REQUESTED,
        )
    )
    return int(total or 0)


async def list_payouts(
    session: AsyncSession,
    *,
    status: PayoutStatus | None,
    party_type: PayoutPartyType | None,
    party_id: uuid.UUID | None,
    limit: int,
    offset: int,
) -> list[Payout]:
    statement = select(Payout)
    if status is not None:
        statement = statement.where(Payout.status == status)
    if party_type is not None:
        statement = statement.where(Payout.party_type == party_type)
    if party_id is not None:
        statement = statement.where(Payout.party_id == party_id)
    result = await session.scalars(
        statement.order_by(Payout.created_at.desc(), Payout.id.desc()).limit(limit).offset(offset)
    )
    return list(result)
