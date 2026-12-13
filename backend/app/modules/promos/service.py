"""Promo codes: admin CRUD, and the checks and maths checkout uses.

A code gives a percent (basis points, optionally capped by
``max_discount_santim``) or fixed discount on the item subtotal of a whole
checkout, never more than that subtotal. The platform funds it: merchant
commission is computed on the full subtotal. ``split_proportionally`` shares
the discount across the checkout's orders by subtotal.

A redemption is a checkout group that uses the code and is not cancelled.
``check_redeemable`` counts them against ``usage_limit`` and
``per_user_limit``; checkout places orders with the code's row locked, so two
checkouts cannot both take its last use.
"""

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ValidationFailed
from app.core.pagination import Page, PageParams
from app.modules.audit.dependencies import AdminActor
from app.modules.audit.service import record_admin_action
from app.modules.promos import repository
from app.modules.promos.errors import (
    PromoCodeInUse,
    PromoCodeInvalid,
    PromoCodeNotFound,
    PromoCodeTaken,
    PromoMinSubtotalNotMet,
    PromoPerUserLimitReached,
    PromoUsageLimitReached,
)
from app.modules.promos.models import DiscountType, PromoCode
from app.modules.promos.schemas import (
    PromoCodeCreateIn,
    PromoCodeOut,
    PromoCodeUpdateIn,
    PromoCodeValues,
)

AUDIT_ENTITY_TYPE = "promo_code"
BPS_DENOMINATOR = 10_000

# ---------------------------------------------------------------------------
# Discount maths (pure)


def discount_for(promo: PromoCode, subtotal_santim: int) -> int:
    """The discount on a checkout with this item subtotal, santim.

    Percent discounts round down to the santim. Never more than the subtotal.
    """
    if promo.discount_type == DiscountType.PERCENT:
        discount = subtotal_santim * promo.discount_value // BPS_DENOMINATOR
    else:
        discount = promo.discount_value
    if promo.max_discount_santim is not None:
        discount = min(discount, promo.max_discount_santim)
    return max(0, min(discount, subtotal_santim))


def split_proportionally(total: int, weights: Sequence[int]) -> list[int]:
    """Split ``total`` into integer parts proportional to ``weights``; the parts sum to ``total``.

    Largest remainder: every part is first rounded down, and the santim left
    over go one each to the largest fractional remainders (ties: earlier
    first). No part exceeds its weight when ``total`` is at most their sum.
    """
    if total < 0 or any(w < 0 for w in weights):
        raise ValueError("total and weights must be non-negative")
    weight_sum = sum(weights)
    if total == 0 or weight_sum == 0:
        if total and not weight_sum:
            raise ValueError("cannot split a positive total over zero weights")
        return [0] * len(weights)
    parts = [total * w // weight_sum for w in weights]
    remainders = [total * w % weight_sum for w in weights]
    leftover = total - sum(parts)
    by_remainder = sorted(range(len(weights)), key=lambda i: (-remainders[i], i))
    for i in by_remainder[:leftover]:
        parts[i] += 1
    return parts


# ---------------------------------------------------------------------------
# Checkout checks


async def check_redeemable(
    session: AsyncSession,
    promo: PromoCode | None,
    *,
    customer_id: uuid.UUID,
    subtotal_santim: int,
    now: datetime,
) -> PromoCode:
    """Raise unless ``promo`` can be used by this customer on this subtotal now."""
    if promo is None:
        raise PromoCodeInvalid(details={"reason": "not_found"})
    if not promo.is_active:
        raise PromoCodeInvalid(details={"reason": "inactive"})
    if now < promo.valid_from:
        raise PromoCodeInvalid(details={"reason": "not_started"})
    if promo.valid_to is not None and now >= promo.valid_to:
        raise PromoCodeInvalid(details={"reason": "expired"})
    if subtotal_santim < promo.min_subtotal_santim:
        raise PromoMinSubtotalNotMet(details={"min_subtotal_santim": promo.min_subtotal_santim})
    if promo.usage_limit is not None:
        used = await repository.count_redemptions(session, promo.id)
        if used >= promo.usage_limit:
            raise PromoUsageLimitReached()
    if promo.per_user_limit is not None:
        used = await repository.count_redemptions(session, promo.id, customer_id=customer_id)
        if used >= promo.per_user_limit:
            raise PromoPerUserLimitReached(details={"per_user_limit": promo.per_user_limit})
    return promo


async def find_by_code(session: AsyncSession, code: str) -> PromoCode | None:
    return await repository.get_by_code(session, code.strip().upper())


async def lock(session: AsyncSession, promo_id: uuid.UUID) -> PromoCode | None:
    """The code's row, locked until the transaction ends (``SELECT ... FOR UPDATE``)."""
    return await repository.get(session, promo_id, for_update=True)


# ---------------------------------------------------------------------------
# Admin


def _values(promo: PromoCode) -> dict[str, Any]:
    return {name: getattr(promo, name) for name in PromoCodeValues.model_fields}


def _out(promo: PromoCode, used_count: int) -> PromoCodeOut:
    return PromoCodeOut(
        id=promo.id,
        code=promo.code,
        used_count=used_count,
        created_at=promo.created_at,
        updated_at=promo.updated_at,
        **_values(promo),
    )


def _audit_snapshot(promo: PromoCode) -> dict[str, Any]:
    values = PromoCodeValues.model_validate(_values(promo)).model_dump(mode="json")
    return {"code": promo.code, **values}


async def _get(session: AsyncSession, promo_id: uuid.UUID, *, for_update: bool) -> PromoCode:
    promo = await repository.get(session, promo_id, for_update=for_update)
    if promo is None:
        raise PromoCodeNotFound()
    return promo


async def list_codes(session: AsyncSession, page: PageParams) -> Page[PromoCodeOut]:
    rows = await repository.list_codes(session, limit=page.fetch_limit, offset=page.offset)
    counts = await repository.count_redemptions_by_code(session, [p.id for p in rows])
    return page.build([_out(p, counts.get(p.id, 0)) for p in rows])


async def get_code(session: AsyncSession, promo_id: uuid.UUID) -> PromoCodeOut:
    promo = await _get(session, promo_id, for_update=False)
    return _out(promo, await repository.count_redemptions(session, promo.id))


async def create_code(
    session: AsyncSession, actor: AdminActor, data: PromoCodeCreateIn
) -> PromoCodeOut:
    promo = PromoCode(code=data.code, **data.model_dump(exclude={"code"}))
    try:
        await repository.add(session, promo)
    except repository.CodeTaken:
        raise PromoCodeTaken() from None
    await record_admin_action(
        session,
        actor,
        action=f"{AUDIT_ENTITY_TYPE}.create",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=promo.id,
        before=None,
        after=_audit_snapshot(promo),
    )
    return _out(promo, 0)


async def update_code(
    session: AsyncSession, actor: AdminActor, promo_id: uuid.UUID, data: PromoCodeUpdateIn
) -> PromoCodeOut:
    """Apply the fields sent, then check the result as a whole (e.g. percent range, window)."""
    promo = await _get(session, promo_id, for_update=True)
    before = _audit_snapshot(promo)
    merged = {**_values(promo), **data.model_dump(exclude_unset=True)}
    try:
        values = PromoCodeValues.model_validate(merged)
    except ValidationError as exc:
        raise ValidationFailed(
            details={
                "errors": [
                    {"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]}
                    for e in exc.errors()
                ]
            }
        ) from None
    for name, value in values.model_dump().items():
        setattr(promo, name, value)
    await repository.save(session)
    await record_admin_action(
        session,
        actor,
        action=f"{AUDIT_ENTITY_TYPE}.update",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=promo.id,
        before=before,
        after=_audit_snapshot(promo),
    )
    return _out(promo, await repository.count_redemptions(session, promo.id))


async def delete_code(session: AsyncSession, actor: AdminActor, promo_id: uuid.UUID) -> None:
    """Only a code no checkout ever used; otherwise 409 ``PROMO_CODE_IN_USE``."""
    promo = await _get(session, promo_id, for_update=True)
    if await repository.is_referenced(session, promo.id):
        raise PromoCodeInUse()
    before = _audit_snapshot(promo)
    await repository.remove(session, promo)
    await record_admin_action(
        session,
        actor,
        action=f"{AUDIT_ENTITY_TYPE}.delete",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=promo_id,
        before=before,
        after=None,
    )
