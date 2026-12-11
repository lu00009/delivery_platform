"""Customer views of their orders, and customer cancellation.

Status changes go through ``state_machine.transition``; this module only reads.
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import Page, PageParams
from app.modules.checkout.schemas import DeliveryAddressOut, OrderItemOptionOut, OrderItemOut
from app.modules.orders import repository, state_machine
from app.modules.orders.errors import OrderNotFound
from app.modules.orders.models import OrderStatus
from app.modules.orders.schemas import (
    CancelIn,
    OrderDetailOut,
    OrderSummaryOut,
    StatusChangeOut,
)
from app.modules.users.models import User


async def list_orders(
    session: AsyncSession, customer: User, page: PageParams
) -> Page[OrderSummaryOut]:
    rows = await repository.list_for_customer(
        session, customer.id, limit=page.fetch_limit, offset=page.offset
    )
    return page.build(
        [
            OrderSummaryOut(
                id=order.id,
                short_code=order.short_code,
                merchant_id=order.merchant_id,
                merchant_name=merchant_name,
                status=order.status,
                item_count=item_count,
                total_santim=order.total_santim,
                created_at=order.created_at,
                updated_at=order.updated_at,
            )
            for order, merchant_name, item_count in rows
        ]
    )


async def get_order(session: AsyncSession, customer: User, order_id: uuid.UUID) -> OrderDetailOut:
    row = await repository.get_for_customer(session, customer.id, order_id)
    if row is None:
        raise OrderNotFound(details={"order_id": str(order_id)})
    order, merchant_name, latitude, longitude = row
    items = await repository.items_of(session, order.id)
    history = await repository.history_of(session, order.id)
    return OrderDetailOut(
        id=order.id,
        short_code=order.short_code,
        merchant_id=order.merchant_id,
        merchant_name=merchant_name,
        status=order.status,
        dispatch_status=order.dispatch_status,
        cancel_reason=order.cancel_reason,
        delivery_address=DeliveryAddressOut(
            latitude=latitude,
            longitude=longitude,
            address_text=order.delivery_address_text,
            landmark=order.delivery_landmark,
            instructions=order.delivery_instructions,
            contact_phone=order.contact_phone,
        ),
        distance_m=order.delivery_distance_m,
        subtotal_santim=order.subtotal_santim,
        delivery_fee_santim=order.delivery_fee_santim,
        service_fee_santim=order.service_fee_santim,
        discount_santim=order.discount_santim,
        total_santim=order.total_santim,
        items=[
            OrderItemOut(
                id=item.id,
                product_id=item.product_id,
                product_name=item.product_name,
                options=[OrderItemOptionOut.model_validate(o) for o in item.options],
                unit_price_santim=item.unit_price_santim,
                quantity=item.quantity,
                line_total_santim=item.line_total_santim,
                note=item.note,
            )
            for item in items
        ],
        created_at=order.created_at,
        updated_at=order.updated_at,
        history=[
            StatusChangeOut(
                from_status=h.from_status,
                to_status=h.to_status,
                actor_role=h.actor_role,
                reason=h.reason,
                created_at=h.created_at,
            )
            for h in history
        ],
    )


async def cancel_order(
    session: AsyncSession, customer: User, order_id: uuid.UUID, data: CancelIn
) -> OrderDetailOut:
    """Cancel the customer's order; the transition table allows it only before the merchant accepts.

    Another customer's order is 404, like a missing one.
    """
    if await repository.get_for_customer(session, customer.id, order_id) is None:
        raise OrderNotFound(details={"order_id": str(order_id)})
    await state_machine.transition(
        session,
        order_id,
        OrderStatus.CANCELLED,
        state_machine.Actor.from_user(customer),
        reason=data.reason,
    )
    return await get_order(session, customer, order_id)
