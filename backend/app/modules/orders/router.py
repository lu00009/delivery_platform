import uuid
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from app.core.errors import ErrorResponse
from app.core.pagination import Page, PageParamsDep
from app.core.storage import StorageDep
from app.db.session import SessionDep
from app.modules.admins.dependencies import OrdersManage, OrdersView
from app.modules.auth.dependencies import require_roles
from app.modules.browse.router import NowDep
from app.modules.deliveries.router import OtpStoreDep
from app.modules.merchants.router import MerchantIdQuery, MerchantMember
from app.modules.orders import service
from app.modules.orders.models import OrderStatus
from app.modules.orders.schemas import (
    AdminCancelIn,
    AdminFailIn,
    AdminOrderDetailOut,
    AdminOrderOut,
    AdminOrderSummaryOut,
    AdminUnlockOtpIn,
    CancelIn,
    MerchantAcceptIn,
    MerchantOrderDetailOut,
    MerchantOrderSummaryOut,
    MerchantRejectIn,
    OrderDetailOut,
    OrderSummaryOut,
)
from app.modules.payments.router import ProviderDep
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/orders", tags=["orders"])
merchant_router = APIRouter(prefix="/merchant/orders", tags=["merchant orders"])
admin_router = APIRouter(prefix="/admin/orders", tags=["admin: orders"])

Customer = Annotated[User, Depends(require_roles(UserRole.CUSTOMER))]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@router.get("", response_model=Page[OrderSummaryOut], responses=_errors(401, 403, 422))
async def list_orders(
    user: Customer, session: SessionDep, page: PageParamsDep
) -> Page[OrderSummaryOut]:
    """The customer's own orders, newest first."""
    return await service.list_orders(session, user, page)


@router.get("/{order_id}", response_model=OrderDetailOut, responses=_errors(401, 403, 404, 422))
async def get_order(
    order_id: uuid.UUID, user: Customer, session: SessionDep, otp_store: OtpStoreDep
) -> OrderDetailOut:
    """One of the customer's orders with its status timeline (oldest change first).

    While the order is ``picked_up`` or ``on_the_way``, ``delivery_otp`` is
    the code the customer gives the courier at the door. 404
    ``ORDER_NOT_FOUND`` for a missing order or another customer's.
    """
    return await service.get_order(session, user, order_id, otp_store)


@router.post(
    "/{order_id}/cancel",
    response_model=OrderDetailOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def cancel_order(
    order_id: uuid.UUID,
    body: CancelIn,
    user: Customer,
    session: SessionDep,
    provider: ProviderDep,
    now: NowDep,
) -> OrderDetailOut:
    """Cancel the order while it is ``pending_payment`` or ``payment_confirmed``.

    Once the merchant has accepted (or the order is final) the answer is 409
    ``INVALID_TRANSITION``; ``details.allowed_next_statuses`` lists what the
    customer may still do (nothing). A merchant accepting at the same moment
    and this call are serialised on the order row: exactly one wins.

    Tracked stock is restored. Unpaid: the checkout's open payment is
    cancelled once no order of it still waits for payment. Paid: this order's
    total is refunded.
    """
    return await service.cancel_order(session, provider, user, order_id, body, now)


# ---------------------------------------------------------------------------
# Merchant (owner or staff of the order's merchant)

_MOVE_ERRORS = _errors(401, 403, 404, 409, 422)


@merchant_router.get(
    "", response_model=Page[MerchantOrderSummaryOut], responses=_errors(401, 403, 404, 422)
)
async def list_merchant_orders(
    user: MerchantMember,
    session: SessionDep,
    page: PageParamsDep,
    merchant_id: MerchantIdQuery = None,
    status: OrderStatus | None = None,
    day: Annotated[
        date | None,
        Query(alias="date", description="Orders placed on this day in Africa/Addis_Ababa."),
    ] = None,
) -> Page[MerchantOrderSummaryOut]:
    """The merchant's paid orders, newest first; unpaid checkouts never show.

    404 ``MERCHANT_NOT_FOUND`` for a merchant the caller does not work for; 422
    ``MERCHANT_ID_REQUIRED`` when they work for several and sent none.
    """
    return await service.list_merchant_orders(session, user, merchant_id, status, day, page)


@merchant_router.get(
    "/{order_id}", response_model=MerchantOrderDetailOut, responses=_errors(401, 403, 404, 422)
)
async def get_merchant_order(
    order_id: uuid.UUID, user: MerchantMember, session: SessionDep
) -> MerchantOrderDetailOut:
    """One order. The customer's phone is masked; ``delivery_address`` is null until accepted.

    404 ``ORDER_NOT_FOUND`` for another merchant's order, like a missing one.
    """
    return await service.get_merchant_order(session, user, order_id)


@merchant_router.post(
    "/{order_id}/accept", response_model=MerchantOrderDetailOut, responses=_MOVE_ERRORS
)
async def accept_order(
    order_id: uuid.UUID, body: MerchantAcceptIn, user: MerchantMember, session: SessionDep
) -> MerchantOrderDetailOut:
    """``payment_confirmed`` -> ``accepted`` with the preparation time (5 to 120 minutes).

    409 ``INVALID_TRANSITION`` if the customer cancelled or the accept timeout
    rejected the order first: changes to one order run one after the other.
    """
    return await service.accept_order(session, user, order_id, body)


@merchant_router.post(
    "/{order_id}/reject", response_model=MerchantOrderDetailOut, responses=_MOVE_ERRORS
)
async def reject_order(
    order_id: uuid.UUID,
    body: MerchantRejectIn,
    user: MerchantMember,
    session: SessionDep,
    provider: ProviderDep,
    now: NowDep,
) -> MerchantOrderDetailOut:
    """``payment_confirmed`` -> ``rejected``: the order's total is refunded and its stock restored.

    ``note`` is required with ``OTHER``. A repeated call is 409
    ``INVALID_TRANSITION`` and refunds nothing more.
    """
    return await service.reject_order(session, provider, user, order_id, body, now)


@merchant_router.post(
    "/{order_id}/preparing", response_model=MerchantOrderDetailOut, responses=_MOVE_ERRORS
)
async def mark_preparing(
    order_id: uuid.UUID, user: MerchantMember, session: SessionDep
) -> MerchantOrderDetailOut:
    """``accepted`` -> ``preparing``."""
    return await service.mark_preparing(session, user, order_id)


@merchant_router.post(
    "/{order_id}/ready", response_model=MerchantOrderDetailOut, responses=_MOVE_ERRORS
)
async def mark_ready(
    order_id: uuid.UUID, user: MerchantMember, session: SessionDep
) -> MerchantOrderDetailOut:
    """``preparing`` -> ``ready_for_pickup``."""
    return await service.mark_ready(session, user, order_id)


# ---------------------------------------------------------------------------
# Admin


@admin_router.get("", response_model=Page[AdminOrderSummaryOut], responses=_errors(401, 403, 422))
async def list_orders_as_admin(
    _actor: OrdersView,
    session: SessionDep,
    page: PageParamsDep,
    needs_attention: Annotated[
        bool | None,
        Query(description="true: the attention queue, oldest flag first; false: the rest."),
    ] = None,
    customer_id: Annotated[
        uuid.UUID | None, Query(description="Only this customer's orders.")
    ] = None,
    status: OrderStatus | None = None,
    merchant_id: Annotated[
        uuid.UUID | None, Query(description="Only this merchant's orders.")
    ] = None,
    courier_id: Annotated[
        uuid.UUID | None, Query(description="Only orders assigned to this courier.")
    ] = None,
    from_date: Annotated[
        date | None, Query(description="Placed on or after this day (Africa/Addis_Ababa).")
    ] = None,
    to_date: Annotated[
        date | None, Query(description="Placed on or before this day (Africa/Addis_Ababa).")
    ] = None,
) -> Page[AdminOrderSummaryOut]:
    """Orders for admins, newest first; with ``needs_attention=true`` the attention queue.

    Each order's ``attention`` says why it is there: ``no_courier``,
    ``delivery_issue`` (``needs_attention_reason`` is the issue type),
    ``otp_locked`` or ``payment_mismatch``. 422 ``INVALID_DATE_RANGE`` when
    ``from_date`` is after ``to_date``.
    """
    return await service.list_admin_orders(
        session,
        needs_attention,
        page,
        customer_id=customer_id,
        status=status,
        merchant_id=merchant_id,
        courier_id=courier_id,
        from_date=from_date,
        to_date=to_date,
    )


@admin_router.get(
    "/{order_id}", response_model=AdminOrderDetailOut, responses=_errors(401, 403, 404, 422)
)
async def get_order_as_admin(
    order_id: uuid.UUID, _actor: OrdersView, session: SessionDep, storage: StorageDep
) -> AdminOrderDetailOut:
    """One order with its parties, items, status history, payment attempts and refunds,
    courier offers and delivery issues. ``allowed_actions`` lists what an admin may do now.
    """
    return await service.get_admin_order(session, storage, order_id)


@admin_router.post("/{order_id}/unlock-otp", response_model=AdminOrderOut, responses=_MOVE_ERRORS)
async def unlock_delivery_otp(
    order_id: uuid.UUID, body: AdminUnlockOtpIn, actor: OrdersManage, session: SessionDep
) -> AdminOrderOut:
    """Let the courier try the delivery code again after too many wrong codes. Audited.

    The code is unchanged and the ``DELIVERY_OTP_LOCKED`` flag cleared. 409
    ``DELIVERY_OTP_NOT_LOCKED`` unless the order is on its way with a locked code.
    """
    return await service.admin_unlock_otp(session, actor, order_id, body)


@admin_router.post("/{order_id}/fail", response_model=AdminOrderOut, responses=_MOVE_ERRORS)
async def fail_order(
    order_id: uuid.UUID, body: AdminFailIn, actor: OrdersManage, session: SessionDep
) -> AdminOrderOut:
    """Mark the order ``failed`` with a reason (no refund). Releases its courier. Audited.

    409 ``INVALID_TRANSITION`` for a finished order.
    """
    return await service.admin_fail(session, actor, order_id, body)


@admin_router.post("/{order_id}/cancel", response_model=AdminOrderOut, responses=_MOVE_ERRORS)
async def cancel_order_as_admin(
    order_id: uuid.UUID,
    body: AdminCancelIn,
    actor: OrdersManage,
    session: SessionDep,
    provider: ProviderDep,
    now: NowDep,
) -> AdminOrderOut:
    """Cancel the order before pickup, refunding ``full``, ``partial`` or ``none``.

    A partial refund is ``amount_santim``. Tracked stock is restored and the
    courier released. Audited. 409 ``INVALID_TRANSITION`` once picked up; 422
    ``REFUND_AMOUNT_INVALID`` for a partial refund not below the order total.
    """
    return await service.admin_cancel(session, provider, actor, order_id, body, now)
