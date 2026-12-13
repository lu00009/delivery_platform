"""Reviews: a customer rates the merchant and the courier of a delivered order.

One review per order and target, by the order's customer only (another
customer's order is 404 ``ORDER_NOT_FOUND``), once the order is
``delivered`` and at most ``REVIEW_WINDOW`` after delivery.

The merchant's or courier's row is locked (``SELECT ... FOR UPDATE``) before
the review is written, and ``rating_avg`` / ``rating_count`` are recomputed
from all its reviews in the same transaction, so concurrent reviews never
lose an update and the average never drifts from rounding.
"""

import uuid
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Final

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.couriers import repository as couriers_repository
from app.modules.couriers.errors import CourierNotFound
from app.modules.couriers.models import Courier
from app.modules.merchants import repository as merchants_repository
from app.modules.merchants.errors import MerchantNotFound
from app.modules.merchants.models import Merchant
from app.modules.orders.errors import OrderNotFound
from app.modules.orders.models import OrderStatus
from app.modules.reviews import repository
from app.modules.reviews.errors import (
    NoCourierToReview,
    OrderNotDelivered,
    ReviewAlreadyExists,
    ReviewWindowClosed,
)
from app.modules.reviews.models import Review, ReviewTarget
from app.modules.reviews.schemas import ReviewCreateIn, ReviewOut
from app.modules.users.models import User

REVIEW_WINDOW: Final = timedelta(days=7)
RATING_STEP: Final = Decimal("0.01")


async def _lock_target(
    session: AsyncSession, target: ReviewTarget, party_id: uuid.UUID
) -> Merchant | Courier:
    match target:
        case ReviewTarget.MERCHANT:
            merchant = await merchants_repository.get(session, party_id, for_update=True)
            if merchant is None:  # merchants with orders are never deleted
                raise MerchantNotFound()
            return merchant
        case ReviewTarget.COURIER:
            courier = await couriers_repository.get(session, party_id, for_update=True)
            if courier is None:
                raise CourierNotFound()
            return courier


async def create_review(
    session: AsyncSession, user: User, order_id: uuid.UUID, data: ReviewCreateIn, now: datetime
) -> ReviewOut:
    order = await repository.customer_order(session, user.id, order_id)
    if order is None:
        raise OrderNotFound(details={"order_id": str(order_id)})
    if order.status != OrderStatus.DELIVERED:
        raise OrderNotDelivered(details={"status": order.status.value})
    delivered_at = await repository.delivered_at(session, order.id)
    if delivered_at is None or now - delivered_at > REVIEW_WINDOW:
        raise ReviewWindowClosed(
            details={
                "delivered_at": delivered_at.isoformat() if delivered_at else None,
                "window_days": REVIEW_WINDOW.days,
            }
        )
    party_id = order.merchant_id if data.target == ReviewTarget.MERCHANT else order.courier_id
    if party_id is None:
        raise NoCourierToReview()

    party = await _lock_target(session, data.target, party_id)
    if await repository.exists_for(session, order.id, data.target):
        raise ReviewAlreadyExists(details={"order_id": str(order.id), "target": data.target.value})
    review = await repository.add(
        session,
        Review(
            order_id=order.id,
            customer_id=user.id,
            target=data.target,
            merchant_id=party_id if data.target == ReviewTarget.MERCHANT else None,
            courier_id=party_id if data.target == ReviewTarget.COURIER else None,
            rating=data.rating,
            comment=data.comment,
        ),
    )
    average, count = await repository.rating_stats(session, data.target, party_id)
    party.rating_avg = average.quantize(RATING_STEP, rounding=ROUND_HALF_UP)
    party.rating_count = count
    await repository.save(session)
    return ReviewOut(
        id=review.id,
        order_id=review.order_id,
        target=review.target,
        merchant_id=review.merchant_id,
        courier_id=review.courier_id,
        rating=review.rating,
        comment=review.comment,
        created_at=review.created_at,
        target_rating_avg=party.rating_avg,
        target_rating_count=party.rating_count,
    )
