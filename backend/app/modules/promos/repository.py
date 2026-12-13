import uuid
from collections.abc import Sequence

from sqlalchemy import ColumnElement, exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.orders.models import CheckoutGroup, CheckoutGroupStatus
from app.modules.promos.models import PromoCode

CODE_UNIQUE_CONSTRAINT = "uq_promo_codes_code"


class CodeTaken(Exception):
    """The ``promo_codes.code`` unique constraint refused the insert."""


async def list_codes(session: AsyncSession, *, limit: int, offset: int) -> list[PromoCode]:
    result = await session.scalars(
        select(PromoCode)
        .order_by(PromoCode.created_at.desc(), PromoCode.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result)


async def get(
    session: AsyncSession, promo_id: uuid.UUID, *, for_update: bool = False
) -> PromoCode | None:
    statement = select(PromoCode).where(PromoCode.id == promo_id)
    if for_update:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    return await session.scalar(statement)


async def get_by_code(
    session: AsyncSession, code: str, *, for_update: bool = False
) -> PromoCode | None:
    statement = select(PromoCode).where(PromoCode.code == code)
    if for_update:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    return await session.scalar(statement)


def _redemptions(promo_ids: Sequence[uuid.UUID]) -> tuple[ColumnElement[bool], ...]:
    return (
        CheckoutGroup.promo_code_id.in_(promo_ids),
        CheckoutGroup.status != CheckoutGroupStatus.CANCELLED,
    )


async def count_redemptions(
    session: AsyncSession, promo_id: uuid.UUID, *, customer_id: uuid.UUID | None = None
) -> int:
    """Checkout groups that used the code and are not cancelled (one customer's, if given)."""
    statement = select(func.count()).select_from(CheckoutGroup).where(*_redemptions([promo_id]))
    if customer_id is not None:
        statement = statement.where(CheckoutGroup.customer_id == customer_id)
    return await session.scalar(statement) or 0


async def count_redemptions_by_code(
    session: AsyncSession, promo_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, int]:
    if not promo_ids:
        return {}
    result = await session.execute(
        select(CheckoutGroup.promo_code_id, func.count())
        .where(*_redemptions(promo_ids))
        .group_by(CheckoutGroup.promo_code_id)
    )
    return {promo_id: count for promo_id, count in result if promo_id is not None}


async def is_referenced(session: AsyncSession, promo_id: uuid.UUID) -> bool:
    """Whether any checkout group (cancelled ones included) points at the code."""
    found = await session.scalar(select(exists().where(CheckoutGroup.promo_code_id == promo_id)))
    return bool(found)


async def add(session: AsyncSession, promo: PromoCode) -> PromoCode:
    """Insert in a savepoint, so a duplicate code leaves the transaction usable."""
    session.add(promo)
    try:
        async with session.begin_nested():
            await session.flush()
    except IntegrityError as exc:
        if CODE_UNIQUE_CONSTRAINT in str(exc.orig):
            raise CodeTaken from exc
        raise
    return promo


async def save(session: AsyncSession) -> None:
    await session.flush()


async def remove(session: AsyncSession, promo: PromoCode) -> None:
    await session.delete(promo)
    await session.flush()
