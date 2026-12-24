"""Orders as customers and merchants see them, and the moves they make.

Status changes go through ``state_machine.transition``; this module only
reads orders and asks for moves.

**Customers** list and read their own orders and cancel before the merchant
accepts.

**Merchants** (owner or staff of the order's merchant) see an order once it
is paid. Another merchant's order is 404 ``ORDER_NOT_FOUND``, like a missing
one. The customer's phone is always masked; the delivery address is shown
only once the order has been accepted. They accept (with their preparation
time), reject, start preparing and mark ready.

**Rejecting** (by the merchant, or by the accept timeout as ``system`` with
``MERCHANT_TIMEOUT``) locks the checkout group and its payment, then the
order: the lock order payments use. The order moves to ``rejected``, its
tracked stock is restored and its total is refunded with
``payments.service.request_refund``, all in one transaction. The customer is
told through the ``order.status_changed`` event the state machine writes.

**The accept timeout** (``expire_unaccepted``, the Celery task scheduled at
``payment_confirmed``) re-reads the order under its lock and rejects it only
if it is still ``payment_confirmed``: a merchant who has just accepted wins.

**Admins** fail an order (any status the transition table allows, no
refund) or cancel it (before pickup) with a full, partial or no refund;
cancelling takes the payments locks like rejecting and restores tracked
stock. Both withdraw the order's open delivery offers, release its courier
(the state machine does) and are audited.
"""

import uuid
from datetime import date, datetime, time, timedelta

import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.pagination import Page, PageParams
from app.core.phone import mask_phone
from app.core.storage import Storage
from app.modules.audit.dependencies import AdminActor
from app.modules.audit.errors import InvalidDateRange
from app.modules.audit.service import record_admin_action
from app.modules.browse.service import LOCAL_TIMEZONE
from app.modules.catalog.icons import order_item_icon
from app.modules.checkout.schemas import DeliveryAddressOut, OrderItemOptionOut, OrderItemOut
from app.modules.deliveries import otp as delivery_otp
from app.modules.deliveries import service as deliveries_service
from app.modules.deliveries.models import DeliveryIssueType
from app.modules.deliveries.otp import DeliveryOtpStore
from app.modules.dispatch import repository as dispatch_repository
from app.modules.ledger import service as ledger
from app.modules.merchants import service as merchants_service
from app.modules.orders import accept_timeout, attention, event_types, repository, state_machine
from app.modules.orders.errors import (
    DeliveryOtpNotLocked,
    OrderNotFound,
    RefundAmountInvalid,
    SettlementRequired,
)
from app.modules.orders.models import (
    ActorRole,
    AttentionReason,
    Order,
    OrderItem,
    OrderStatus,
    OrderStatusHistory,
    SettlementChoice,
)
from app.modules.orders.schemas import (
    AdminCancelIn,
    AdminCourierPartyOut,
    AdminDeliveryIssueOut,
    AdminFailIn,
    AdminMerchantPartyOut,
    AdminOfferOut,
    AdminOrderAction,
    AdminOrderDetailOut,
    AdminOrderOut,
    AdminOrderPaymentOut,
    AdminOrderSummaryOut,
    AdminPartyOut,
    AdminPaymentAttemptOut,
    AdminRefundOut,
    AdminStatusChangeOut,
    AdminUnlockOtpIn,
    AttentionCategory,
    CancelIn,
    MerchantAcceptIn,
    MerchantDeliveryAddressOut,
    MerchantOrderDetailOut,
    MerchantOrderSummaryOut,
    MerchantRejectIn,
    OrderCourierOut,
    OrderDetailOut,
    OrderPaymentOut,
    OrderSummaryOut,
    RefundChoice,
    SettlementIn,
    StatusChangeOut,
)
from app.modules.payments import repository as payments_repository
from app.modules.payments import service as payments_service
from app.modules.payments.errors import PaymentNotRefundable
from app.modules.payments.models import Payment, RefundStatus
from app.modules.payments.providers import PaymentProvider
from app.modules.uploads import service as uploads_service
from app.modules.uploads.models import UploadPurpose
from app.modules.users.models import User

logger = structlog.get_logger(__name__)

REASON_MERCHANT_TIMEOUT = "MERCHANT_TIMEOUT"
REFUND_REASON_PREFIX = "ORDER_REJECTED"
ADMIN_CANCEL_REFUND_PREFIX = "ORDER_CANCELLED_BY_ADMIN"
CUSTOMER_CANCEL_REFUND_PREFIX = "ORDER_CANCELLED_BY_CUSTOMER"
# Before pickup the goods are still at the merchant, so failing the order puts
# its tracked stock back; after pickup they have left the shop.
STOCK_RETURNABLE_STATUSES = frozenset(
    {
        OrderStatus.PENDING_PAYMENT,
        OrderStatus.PAYMENT_CONFIRMED,
        OrderStatus.ACCEPTED,
        OrderStatus.PREPARING,
        OrderStatus.READY_FOR_PICKUP,
        OrderStatus.COURIER_ASSIGNED,
    }
)
AUDIT_ENTITY_TYPE = "order"
# The customer may call the courier only while the courier is on the order.
COURIER_PHONE_VISIBLE_STATUSES = frozenset(
    {OrderStatus.COURIER_ASSIGNED, OrderStatus.PICKED_UP, OrderStatus.ON_THE_WAY}
)
# Where the courier is matters to the customer only once they carry the order.
COURIER_LOCATION_VISIBLE_STATUSES = frozenset({OrderStatus.PICKED_UP, OrderStatus.ON_THE_WAY})
SWEEP_BATCH_SIZE = 100


def _item_out(item: OrderItem) -> OrderItemOut:
    return OrderItemOut(
        id=item.id,
        product_id=item.product_id,
        product_name=item.product_name,
        icon_key=order_item_icon(item.icon_key, item.product_name),
        options=[OrderItemOptionOut.model_validate(o) for o in item.options],
        unit_price_santim=item.unit_price_santim,
        quantity=item.quantity,
        line_total_santim=item.line_total_santim,
        note=item.note,
    )


def _history_out(history: list[OrderStatusHistory]) -> list[StatusChangeOut]:
    return [
        StatusChangeOut(
            from_status=h.from_status,
            to_status=h.to_status,
            actor_role=h.actor_role,
            reason=h.reason,
            created_at=h.created_at,
        )
        for h in history
    ]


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


async def _courier_out(session: AsyncSession, order: Order) -> OrderCourierOut | None:
    if order.courier_id is None:
        return None
    row = await repository.courier_card(session, order.courier_id)
    if row is None:
        return None
    courier, phone, latitude, longitude = row
    located = order.status in COURIER_LOCATION_VISIBLE_STATUSES and latitude is not None
    return OrderCourierOut(
        full_name=courier.full_name,
        vehicle_type=courier.vehicle_type,
        rating_avg=courier.rating_avg,
        rating_count=courier.rating_count,
        phone=phone if order.status in COURIER_PHONE_VISIBLE_STATUSES else None,
        latitude=latitude if located else None,
        longitude=longitude if located else None,
        location_at=courier.last_location_at if located else None,
    )


async def _payment_out(session: AsyncSession, order: Order) -> OrderPaymentOut:
    group = await repository.checkout_group(session, order.checkout_group_id)
    payment = await payments_repository.payment_for_group(session, group.id)
    return OrderPaymentOut(
        method=group.payment_method,
        provider=payment.provider if payment else None,
        status=payment.status if payment else None,
        reference=(payment.provider_reference or payment.tx_ref) if payment else None,
        amount_santim=payment.amount_santim if payment else None,
        paid_at=payment.paid_at if payment else None,
    )


async def get_order(
    session: AsyncSession,
    customer: User,
    order_id: uuid.UUID,
    otp_store: DeliveryOtpStore | None = None,
) -> OrderDetailOut:
    """The customer's order; with ``otp_store``, the delivery code while it is on its way."""
    row = await repository.get_for_customer(session, customer.id, order_id)
    if row is None:
        raise OrderNotFound(details={"order_id": str(order_id)})
    order, merchant_name, latitude, longitude = row
    items = await repository.items_of(session, order.id)
    history = await repository.history_of(session, order.id)
    accepted_at = await repository.accepted_at(session, order.id)
    return OrderDetailOut(
        id=order.id,
        short_code=order.short_code,
        merchant_id=order.merchant_id,
        merchant_name=merchant_name,
        status=order.status,
        dispatch_status=order.dispatch_status,
        delivery_otp=(
            await deliveries_service.customer_otp(otp_store, order) if otp_store else None
        ),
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
        items=[_item_out(item) for item in items],
        created_at=order.created_at,
        updated_at=order.updated_at,
        history=_history_out(history),
        can_cancel=state_machine.is_allowed(
            order.status, OrderStatus.CANCELLED, state_machine.CUSTOMER
        ),
        prep_ready_at=(
            accepted_at + timedelta(minutes=order.merchant_prep_min) if accepted_at else None
        ),
        courier=await _courier_out(session, order),
        payment=await _payment_out(session, order),
        reviewed_targets=await repository.reviewed_targets(session, order.id),
    )


async def cancel_order(
    session: AsyncSession,
    provider: PaymentProvider,
    customer: User,
    order_id: uuid.UUID,
    data: CancelIn,
    now: datetime,
) -> OrderDetailOut:
    """Cancel the customer's order; the transition table allows it only before the merchant accepts.

    Takes the payments locks (group, payment, then order), like rejecting.

    - ``pending_payment``: tracked stock is restored; once no other order of
      the checkout still waits for payment, its open payment and the group
      are cancelled.
    - ``payment_confirmed``: tracked stock is restored and this order's total
      (only this order's, in a multi-merchant checkout) is refunded, with its
      ledger entries, in the same transaction.

    Another customer's order is 404, like a missing one. A second cancel is
    409 ``INVALID_TRANSITION`` and restores nothing.
    """
    if await repository.get_for_customer(session, customer.id, order_id) is None:
        raise OrderNotFound(details={"order_id": str(order_id)})
    order, payment = await _lock_for_reject(session, order_id)
    previous = order.status
    await state_machine.transition(
        session,
        order_id,
        OrderStatus.CANCELLED,
        state_machine.Actor.from_user(customer),
        reason=data.reason,
    )
    await payments_service.restore_stock(session, [order.id])
    if previous == OrderStatus.PENDING_PAYMENT:
        await payments_service.close_unpaid_group(session, order.checkout_group_id, payment)
    elif previous == OrderStatus.PAYMENT_CONFIRMED:
        if payment is None:
            # Only an order confirmed by hand, without a payment row, gets here.
            logger.error("order.cancelled_without_payment", order_id=str(order.id))
        else:
            await payments_service.request_refund(
                session,
                provider,
                payment.id,
                amount_santim=order.total_santim,
                reason=f"{CUSTOMER_CANCEL_REFUND_PREFIX}: {data.reason}",
                order_id=order.id,
                now=now,
            )
    return await get_order(session, customer, order_id)


# ---------------------------------------------------------------------------
# Merchant views


def _local_day_utc(day: date) -> tuple[datetime, datetime]:
    """The UTC instants where ``day`` in Africa/Addis_Ababa starts and the next day starts."""
    start = datetime.combine(day, time.min, tzinfo=LOCAL_TIMEZONE)
    return start, start + timedelta(days=1)


def _accept_deadline(
    status: OrderStatus, confirmed_at: datetime | None, timeout_sec: int
) -> datetime | None:
    """When the accept timeout rejects the order; None once it no longer waits for the merchant.

    Uses the timeout in force now, so a settings change moves the deadline the
    sweep enforces; an already queued timeout task still fires at its own time.
    """
    if status != OrderStatus.PAYMENT_CONFIRMED or confirmed_at is None:
        return None
    return confirmed_at + timedelta(seconds=timeout_sec)


async def list_merchant_orders(
    session: AsyncSession,
    user: User,
    merchant_id: uuid.UUID | None,
    status: OrderStatus | None,
    day: date | None,
    page: PageParams,
) -> Page[MerchantOrderSummaryOut]:
    merchant = await merchants_service.resolve_staff_merchant(session, user, merchant_id)
    created_from, created_before = _local_day_utc(day) if day else (None, None)
    rows = await repository.list_for_merchant(
        session,
        merchant.id,
        status=status,
        created_from=created_from,
        created_before=created_before,
        limit=page.fetch_limit,
        offset=page.offset,
    )
    timeout_sec = await accept_timeout.timeout_seconds(session)
    return page.build(
        [
            MerchantOrderSummaryOut(
                id=order.id,
                short_code=order.short_code,
                status=order.status,
                dispatch_status=order.dispatch_status,
                item_count=item_count,
                subtotal_santim=order.subtotal_santim,
                total_santim=order.total_santim,
                prep_minutes=order.merchant_prep_min,
                created_at=order.created_at,
                accepted_at=accepted_at,
                accept_deadline_at=_accept_deadline(order.status, confirmed_at, timeout_sec),
                updated_at=order.updated_at,
            )
            for order, item_count, accepted_at, confirmed_at in rows
        ]
    )


async def get_merchant_order(
    session: AsyncSession, user: User, order_id: uuid.UUID
) -> MerchantOrderDetailOut:
    """404 ``ORDER_NOT_FOUND`` unless ``user`` works for the order's merchant and it is paid."""
    row = await repository.get_for_merchant_staff(session, user.id, order_id)
    if row is None:
        raise OrderNotFound(details={"order_id": str(order_id)})
    order, latitude, longitude, accepted_at, confirmed_at = row
    timeout_sec = await accept_timeout.timeout_seconds(session)
    items = await repository.items_of(session, order.id)
    history = await repository.history_of(session, order.id)
    address = (
        MerchantDeliveryAddressOut(
            latitude=latitude,
            longitude=longitude,
            address_text=order.delivery_address_text,
            landmark=order.delivery_landmark,
            instructions=order.delivery_instructions,
        )
        if accepted_at is not None
        else None
    )
    return MerchantOrderDetailOut(
        id=order.id,
        short_code=order.short_code,
        merchant_id=order.merchant_id,
        status=order.status,
        dispatch_status=order.dispatch_status,
        cancel_reason=order.cancel_reason,
        customer_phone_masked=mask_phone(order.contact_phone),
        delivery_address=address,
        distance_m=order.delivery_distance_m,
        prep_minutes=order.merchant_prep_min,
        subtotal_santim=order.subtotal_santim,
        commission_santim=order.commission_santim,
        total_santim=order.total_santim,
        items=[_item_out(item) for item in items],
        created_at=order.created_at,
        accepted_at=accepted_at,
        accept_deadline_at=_accept_deadline(order.status, confirmed_at, timeout_sec),
        updated_at=order.updated_at,
        history=_history_out(history),
    )


async def _require_merchant_order(session: AsyncSession, user: User, order_id: uuid.UUID) -> None:
    if await repository.get_for_merchant_staff(session, user.id, order_id) is None:
        raise OrderNotFound(details={"order_id": str(order_id)})


# ---------------------------------------------------------------------------
# Merchant moves


async def accept_order(
    session: AsyncSession, user: User, order_id: uuid.UUID, data: MerchantAcceptIn
) -> MerchantOrderDetailOut:
    """``payment_confirmed`` -> ``accepted``; ``prep_minutes`` replaces the default estimate."""
    await _require_merchant_order(session, user, order_id)

    def set_prep_time(order: Order) -> None:
        order.merchant_prep_min = data.prep_minutes

    await state_machine.transition(
        session,
        order_id,
        OrderStatus.ACCEPTED,
        state_machine.Actor.from_user(user),
        meta={"prep_minutes": data.prep_minutes},
        extra_changes=set_prep_time,
    )
    return await get_merchant_order(session, user, order_id)


async def mark_preparing(
    session: AsyncSession, user: User, order_id: uuid.UUID
) -> MerchantOrderDetailOut:
    await _require_merchant_order(session, user, order_id)
    await state_machine.transition(
        session, order_id, OrderStatus.PREPARING, state_machine.Actor.from_user(user)
    )
    return await get_merchant_order(session, user, order_id)


async def mark_ready(
    session: AsyncSession, user: User, order_id: uuid.UUID
) -> MerchantOrderDetailOut:
    await _require_merchant_order(session, user, order_id)
    await state_machine.transition(
        session, order_id, OrderStatus.READY_FOR_PICKUP, state_machine.Actor.from_user(user)
    )
    return await get_merchant_order(session, user, order_id)


async def _lock_for_reject(
    session: AsyncSession, order_id: uuid.UUID
) -> tuple[Order, Payment | None]:
    """Lock the order's checkout group and payment, then the order (the payments lock order)."""
    unlocked = await repository.get_order(session, order_id)
    if unlocked is None:
        raise OrderNotFound(details={"order_id": str(order_id)})
    payment = await payments_service.lock_payment_of_group(session, unlocked.checkout_group_id)
    order = await repository.lock_order(session, order_id)
    if order is None:  # orders are never deleted
        raise OrderNotFound(details={"order_id": str(order_id)})
    return order, payment


async def _reject_locked(
    session: AsyncSession,
    provider: PaymentProvider,
    order: Order,
    payment: Payment | None,
    actor: state_machine.Actor,
    reason_code: str,
    note: str | None,
    now: datetime,
) -> None:
    """Reject the locked order, restore its stock and refund its total."""
    meta: dict[str, object] = {"reason_code": reason_code, "refund_santim": order.total_santim}
    if note is not None:
        meta["note"] = note
    if payment is not None:
        meta["payment_id"] = str(payment.id)
    await state_machine.transition(
        session, order.id, OrderStatus.REJECTED, actor, reason=reason_code, meta=meta
    )
    await payments_service.restore_stock(session, [order.id])
    if payment is None:
        # Only an order confirmed by hand, without a payment row, gets here.
        logger.error("order.rejected_without_payment", order_id=str(order.id))
        return
    await payments_service.request_refund(
        session,
        provider,
        payment.id,
        amount_santim=order.total_santim,
        reason=f"{REFUND_REASON_PREFIX}: {reason_code}",
        order_id=order.id,
        now=now,
    )


async def reject_order(
    session: AsyncSession,
    provider: PaymentProvider,
    user: User,
    order_id: uuid.UUID,
    data: MerchantRejectIn,
    now: datetime,
) -> MerchantOrderDetailOut:
    """``payment_confirmed`` -> ``rejected``; stock restored, total refunded."""
    await _require_merchant_order(session, user, order_id)
    order, payment = await _lock_for_reject(session, order_id)
    await _reject_locked(
        session,
        provider,
        order,
        payment,
        state_machine.Actor.from_user(user),
        data.reason_code.value,
        data.note,
        now,
    )
    return await get_merchant_order(session, user, order_id)


# ---------------------------------------------------------------------------
# Accept timeout (Celery)


async def expire_unaccepted(
    sessionmaker: async_sessionmaker[AsyncSession],
    provider: PaymentProvider,
    order_id: uuid.UUID,
    now: datetime,
) -> bool:
    """Reject the order with ``MERCHANT_TIMEOUT`` if, under its lock, it is still unaccepted.

    True if it did. Running it again, or after the merchant answered, changes nothing.
    """
    async with sessionmaker() as session:
        unlocked = await repository.get_order(session, order_id)
        if unlocked is None or unlocked.status != OrderStatus.PAYMENT_CONFIRMED:
            return False
        order, payment = await _lock_for_reject(session, order_id)
        # Re-read under the lock: the merchant may have accepted since the read above.
        if order.status != OrderStatus.PAYMENT_CONFIRMED:
            return False
        await _reject_locked(
            session,
            provider,
            order,
            payment,
            state_machine.Actor.system(),
            REASON_MERCHANT_TIMEOUT,
            None,
            now,
        )
        await session.commit()
    logger.info("order.accept_timeout_rejected", order_id=str(order_id))
    return True


async def sweep_unaccepted(
    sessionmaker: async_sessionmaker[AsyncSession], provider: PaymentProvider, now: datetime
) -> int:
    """Beat, every minute: reject ``payment_confirmed`` orders past ``merchant_accept_timeout_sec``.

    Catches accept-timeout tasks that were lost. Each order goes through
    ``expire_unaccepted`` (its own transaction, re-checked under the lock, with
    the refund), so running it again, or after the merchant accepted, changes
    nothing. Returns the orders rejected.
    """
    async with sessionmaker() as session:
        timeout = await accept_timeout.timeout_seconds(session)
        order_ids = await repository.overdue_confirmed_order_ids(
            session, now - timedelta(seconds=timeout), SWEEP_BATCH_SIZE
        )
    rejected = errors = 0
    for order_id in order_ids:
        try:
            if await expire_unaccepted(sessionmaker, provider, order_id, now):
                rejected += 1
        except Exception:
            errors += 1
            logger.exception("order.sweep_unaccepted_failed", order_id=str(order_id))
    logger.info(
        "order.sweep_unaccepted", candidates=len(order_ids), rejected=rejected, errors=errors
    )
    return rejected


# ---------------------------------------------------------------------------
# Admin


def _admin_snapshot(order: Order) -> dict[str, object]:
    return {
        "status": order.status.value,
        "courier_id": str(order.courier_id) if order.courier_id else None,
        "cancel_reason": order.cancel_reason,
    }


PICKED_UP_STATUSES = frozenset({OrderStatus.PICKED_UP, OrderStatus.ON_THE_WAY})


def _require_settlement(unrefunded: int, settlement: SettlementIn | None) -> None:
    """Refuse (before anything is written or refunded) when paid money would be left unsettled."""
    if unrefunded > 0 and settlement is None:
        raise SettlementRequired(details={"unrefunded_santim": unrefunded})


async def _settle(
    session: AsyncSession, order: Order, settlement: SettlementIn | None, *, picked_up: bool
) -> dict[str, object]:
    """Post the settlement of what the customer still holds for the order; the audit fields."""
    if settlement is None:
        return {}
    settled = await ledger.record_settlement(session, order, settlement.choice, picked_up=picked_up)
    if settled <= 0:
        return {}
    order.settlement = settlement.choice.value
    order.settlement_reason = settlement.reason
    await repository.save(session)
    return {
        "settlement": settlement.choice.value,
        "settlement_reason": settlement.reason,
        "settled_santim": settled,
    }


def _admin_fields(order: Order) -> dict[str, object]:
    return {
        "id": order.id,
        "short_code": order.short_code,
        "status": order.status,
        "dispatch_status": order.dispatch_status,
        "courier_id": order.courier_id,
        "needs_attention": order.needs_attention,
        "needs_attention_reason": order.needs_attention_reason,
        "needs_attention_at": order.needs_attention_at,
        "cancel_reason": order.cancel_reason,
        "total_santim": order.total_santim,
        "settlement": SettlementChoice(order.settlement) if order.settlement else None,
        "settlement_reason": order.settlement_reason,
        "updated_at": order.updated_at,
    }


async def admin_order_out(
    session: AsyncSession, order_id: uuid.UUID, refund_santim: int | None = None
) -> AdminOrderOut:
    order = await repository.get_order(session, order_id)
    if order is None:
        raise OrderNotFound(details={"order_id": str(order_id)})
    return AdminOrderOut.model_validate({**_admin_fields(order), "refund_santim": refund_santim})


async def _withdraw_offers(session: AsyncSession, order: Order, actor: AdminActor) -> None:
    withdrawn = await dispatch_repository.withdraw_offers_of_order(session, order.id)
    await state_machine.record_offers_revoked(
        session,
        order,
        withdrawn,
        event_types.REVOKED_WITHDRAWN,
        state_machine.Actor.from_user(actor.user),
    )


async def admin_fail(
    session: AsyncSession, actor: AdminActor, order_id: uuid.UUID, data: AdminFailIn
) -> AdminOrderOut:
    """Move the order to ``failed`` (no refund). Audited.

    If the customer paid for the order, ``settlement`` says where that money
    goes (422 ``SETTLEMENT_REQUIRED`` without it); its ledger entries are
    posted in the same transaction, so the customer is left with no balance
    for the order. The courier earns its fee under ``compensate_merchant``
    only if the order was picked up.
    """
    unlocked = await repository.get_order(session, order_id)
    if unlocked is None:
        raise OrderNotFound(details={"order_id": str(order_id)})
    _require_settlement(await ledger.customer_held_for_order(session, unlocked), data.settlement)
    before = _admin_snapshot(unlocked)
    previous = unlocked.status
    order = await state_machine.transition(
        session,
        order_id,
        OrderStatus.FAILED,
        state_machine.Actor.from_user(actor.user),
        reason=data.reason,
    )
    await _withdraw_offers(session, order, actor)
    if previous in STOCK_RETURNABLE_STATUSES:
        await payments_service.restore_stock(session, [order.id])
    settled = await _settle(
        session, order, data.settlement, picked_up=previous in PICKED_UP_STATUSES
    )
    await record_admin_action(
        session,
        actor,
        action="order.fail",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=order.id,
        before=before,
        after={**_admin_snapshot(order), **settled},
    )
    return await admin_order_out(session, order.id)


async def admin_cancel(
    session: AsyncSession,
    provider: PaymentProvider,
    actor: AdminActor,
    order_id: uuid.UUID,
    data: AdminCancelIn,
    now: datetime,
) -> AdminOrderOut:
    """Cancel the order (only before pickup), restore its stock and refund as asked. Audited.

    ``full`` refunds the order total, ``partial`` ``amount_santim`` (less
    than the total, else 422 ``REFUND_AMOUNT_INVALID``), ``none`` nothing.
    With ``partial`` or ``none`` on a paid order, ``settlement`` says where
    the rest goes (422 ``SETTLEMENT_REQUIRED`` without it); its ledger
    entries are posted in the same transaction, leaving the customer no
    balance for the order.
    """
    order, payment = await _lock_for_reject(session, order_id)
    before = _admin_snapshot(order)
    amount = {
        RefundChoice.FULL: order.total_santim,
        RefundChoice.PARTIAL: data.amount_santim,
        RefundChoice.NONE: None,
    }[data.refund]
    if data.refund == RefundChoice.PARTIAL and (amount is None or amount >= order.total_santim):
        raise RefundAmountInvalid(
            details={"amount_santim": amount, "total_santim": order.total_santim}
        )
    held = await ledger.customer_held_for_order(session, order)
    _require_settlement(held - (amount or 0), data.settlement)
    meta: dict[str, object] = {"refund": data.refund.value, "refund_santim": amount or 0}
    order = await state_machine.transition(
        session,
        order.id,
        OrderStatus.CANCELLED,
        state_machine.Actor.from_user(actor.user),
        reason=data.reason,
        meta=meta,
    )
    await _withdraw_offers(session, order, actor)
    await payments_service.restore_stock(session, [order.id])
    if amount is not None:
        if payment is None:
            raise PaymentNotRefundable(details={"status": None})
        await payments_service.request_refund(
            session,
            provider,
            payment.id,
            amount_santim=amount,
            reason=f"{ADMIN_CANCEL_REFUND_PREFIX}: {data.reason}",
            order_id=order.id,
            now=now,
        )
    # Before pickup (admins cancel only then): the courier earns nothing.
    settled = await _settle(session, order, data.settlement, picked_up=False)
    await record_admin_action(
        session,
        actor,
        action="order.cancel",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=order.id,
        before=before,
        after={
            **_admin_snapshot(order),
            "refund": data.refund.value,
            "refund_santim": amount,
            **settled,
        },
    )
    return await admin_order_out(session, order.id, refund_santim=amount)


# ---------------------------------------------------------------------------
# Admin: the attention queue and unlocking a delivery code

_ATTENTION_CATEGORIES: dict[str, AttentionCategory] = {
    AttentionReason.NO_COURIER_FOUND.value: AttentionCategory.NO_COURIER,
    AttentionReason.DELIVERY_OTP_LOCKED.value: AttentionCategory.OTP_LOCKED,
    AttentionReason.PAYMENT_MISMATCH.value: AttentionCategory.PAYMENT_MISMATCH,
    **{issue.value: AttentionCategory.DELIVERY_ISSUE for issue in DeliveryIssueType},
}
OTP_LOCKABLE_STATUSES = frozenset({OrderStatus.PICKED_UP, OrderStatus.ON_THE_WAY})


def attention_category(order: Order) -> AttentionCategory | None:
    if not order.needs_attention:
        return None
    return _ATTENTION_CATEGORIES.get(order.needs_attention_reason or "", AttentionCategory.OTHER)


async def list_admin_orders(
    session: AsyncSession,
    needs_attention: bool | None,
    page: PageParams,
    *,
    customer_id: uuid.UUID | None = None,
    status: OrderStatus | None = None,
    merchant_id: uuid.UUID | None = None,
    courier_id: uuid.UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
) -> Page[AdminOrderSummaryOut]:
    """``from_date`` / ``to_date``: the day the order was placed in Addis Ababa, inclusive."""
    if from_date and to_date and from_date > to_date:
        raise InvalidDateRange()
    orders = await repository.list_for_admin(
        session,
        needs_attention=needs_attention,
        customer_id=customer_id,
        status=status,
        merchant_id=merchant_id,
        courier_id=courier_id,
        created_from=_local_day_utc(from_date)[0] if from_date else None,
        created_before=_local_day_utc(to_date)[1] if to_date else None,
        limit=page.fetch_limit,
        offset=page.offset,
    )
    return page.build(
        [
            AdminOrderSummaryOut.model_validate(
                {
                    **_admin_fields(order),
                    "merchant_id": order.merchant_id,
                    "merchant_name": merchant_name,
                    "customer_id": order.customer_id,
                    "attention": attention_category(order),
                    "created_at": order.created_at,
                }
            )
            for order, merchant_name in orders
        ]
    )


async def admin_unlock_otp(
    session: AsyncSession, actor: AdminActor, order_id: uuid.UUID, data: AdminUnlockOtpIn
) -> AdminOrderOut:
    """Give the courier new delivery-code attempts after too many wrong codes. Audited.

    The code itself is unchanged. Clears the ``DELIVERY_OTP_LOCKED`` flag.
    """
    order = await repository.lock_order(session, order_id)
    if order is None:
        raise OrderNotFound(details={"order_id": str(order_id)})
    if (
        order.status not in OTP_LOCKABLE_STATUSES
        or order.delivery_otp_attempts < delivery_otp.MAX_ATTEMPTS
    ):
        raise DeliveryOtpNotLocked(
            details={
                "current_status": order.status.value,
                "otp_attempts": order.delivery_otp_attempts,
            }
        )
    before = {
        "delivery_otp_attempts": order.delivery_otp_attempts,
        "needs_attention_reason": order.needs_attention_reason,
    }
    order.delivery_otp_attempts = 0
    if order.needs_attention_reason == AttentionReason.DELIVERY_OTP_LOCKED.value:
        attention.clear_flag(order)
    await repository.save(session)
    await record_admin_action(
        session,
        actor,
        action="order.unlock_otp",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=order.id,
        before=before,
        after={
            "delivery_otp_attempts": 0,
            "needs_attention_reason": order.needs_attention_reason,
            "reason": data.reason,
        },
    )
    return await admin_order_out(session, order.id)


# ---------------------------------------------------------------------------
# Admin order detail

ISSUE_PHOTO_URL_EXPIRES_SECONDS = 300
# The same set as dispatch.service.REASSIGNABLE_STATUSES (not imported: dispatch
# imports this module).
ADMIN_REASSIGNABLE_STATUSES = dispatch_repository.DISPATCHABLE_STATUSES | {
    OrderStatus.COURIER_ASSIGNED
}


def admin_allowed_actions(order: Order) -> list[AdminOrderAction]:
    actions = []
    if order.status in ADMIN_REASSIGNABLE_STATUSES:
        actions.append(AdminOrderAction.REASSIGN)
    if state_machine.is_allowed(order.status, OrderStatus.CANCELLED, ActorRole.ADMIN):
        actions.append(AdminOrderAction.CANCEL)
    if state_machine.is_allowed(order.status, OrderStatus.FAILED, ActorRole.ADMIN):
        actions.append(AdminOrderAction.FAIL)
    if (
        order.status in OTP_LOCKABLE_STATUSES
        and order.delivery_otp_attempts >= delivery_otp.MAX_ATTEMPTS
    ):
        actions.append(AdminOrderAction.UNLOCK_OTP)
    return actions


async def _admin_courier(session: AsyncSession, order: Order) -> AdminCourierPartyOut | None:
    if order.courier_id is None:
        return None
    row = await repository.courier_card(session, order.courier_id)
    if row is None:
        return None
    courier, phone, latitude, longitude = row
    return AdminCourierPartyOut(
        id=courier.id,
        name=courier.full_name,
        phone=phone,
        vehicle_type=courier.vehicle_type,
        is_online=courier.is_online,
        latitude=latitude,
        longitude=longitude,
        location_at=courier.last_location_at,
    )


async def _admin_payment(session: AsyncSession, order: Order) -> AdminOrderPaymentOut:
    group = await repository.checkout_group(session, order.checkout_group_id)
    attempts = await repository.payments_of_group(session, group.id)
    refunds = await repository.refunds_of_order(session, order.id)
    return AdminOrderPaymentOut(
        method=group.payment_method,
        checkout_total_santim=group.total_santim,
        attempts=[
            AdminPaymentAttemptOut(
                id=p.id,
                provider=p.provider,
                status=p.status,
                tx_ref=p.tx_ref,
                provider_reference=p.provider_reference,
                amount_santim=p.amount_santim,
                paid_at=p.paid_at,
                created_at=p.created_at,
            )
            for p in attempts
        ],
        refunds=[
            AdminRefundOut(
                id=r.id,
                amount_santim=r.amount_santim,
                reason=r.reason,
                status=r.status,
                provider_reference=r.provider_reference,
                failure_reason=r.failure_reason,
                processed_at=r.processed_at,
                created_at=r.created_at,
            )
            for r in refunds
        ],
        refunded_santim=sum(r.amount_santim for r in refunds if r.status != RefundStatus.FAILED),
    )


async def get_admin_order(
    session: AsyncSession, storage: Storage, order_id: uuid.UUID
) -> AdminOrderDetailOut:
    """The order with its parties, items, status history, payment, offers and delivery issues."""
    row = await repository.get_for_admin(session, order_id)
    if row is None:
        raise OrderNotFound(details={"order_id": str(order_id)})
    order, merchant, shop_lat, shop_lng, drop_lat, drop_lng, customer = row
    items = await repository.items_of(session, order.id)
    history = await repository.history_of(session, order.id)
    offers = await repository.offers_of_order(session, order.id)
    issues = await repository.issues_of_order(session, order.id)
    photo_bucket = uploads_service.bucket_for(UploadPurpose.DELIVERY_ISSUE_PHOTO)
    return AdminOrderDetailOut.model_validate(
        {
            **_admin_fields(order),
            "merchant_id": order.merchant_id,
            "merchant_name": merchant.name,
            "customer_id": order.customer_id,
            "attention": attention_category(order),
            "created_at": order.created_at,
            "customer": AdminPartyOut(
                id=customer.id, name=customer.full_name or "", phone=customer.phone
            ),
            "merchant": AdminMerchantPartyOut(
                id=merchant.id,
                name=merchant.name,
                phone=await repository.merchant_owner_phone(session, merchant),
                latitude=shop_lat,
                longitude=shop_lng,
            ),
            "courier": await _admin_courier(session, order),
            "delivery_address": DeliveryAddressOut(
                latitude=drop_lat,
                longitude=drop_lng,
                address_text=order.delivery_address_text,
                landmark=order.delivery_landmark,
                instructions=order.delivery_instructions,
                contact_phone=order.contact_phone,
            ),
            "distance_m": order.delivery_distance_m,
            "items": [_item_out(item) for item in items],
            "subtotal_santim": order.subtotal_santim,
            "delivery_fee_santim": order.delivery_fee_santim,
            "service_fee_santim": order.service_fee_santim,
            "discount_santim": order.discount_santim,
            "commission_santim": order.commission_santim,
            "courier_earning_santim": order.courier_earning_santim,
            "merchant_prep_min": order.merchant_prep_min,
            "delivery_otp_attempts": order.delivery_otp_attempts,
            "history": [
                AdminStatusChangeOut(
                    from_status=h.from_status,
                    to_status=h.to_status,
                    actor_role=h.actor_role,
                    actor_user_id=h.actor_user_id,
                    reason=h.reason,
                    created_at=h.created_at,
                )
                for h in history
            ],
            "payment": await _admin_payment(session, order),
            "offers": [
                AdminOfferOut(
                    id=offer.id,
                    courier_id=offer.courier_id,
                    courier_name=courier_name,
                    status=offer.status,
                    round=offer.round,
                    distance_m=offer.distance_m,
                    radius_m=offer.radius_m,
                    expires_at=offer.expires_at,
                    responded_at=offer.responded_at,
                    decline_reason=offer.decline_reason,
                    created_at=offer.created_at,
                )
                for offer, courier_name in offers
            ],
            "delivery_issues": [
                AdminDeliveryIssueOut(
                    id=issue.id,
                    courier_id=issue.courier_id,
                    type=issue.type,
                    note=issue.note,
                    photo_url=(
                        storage.presign_get(
                            photo_bucket,
                            issue.photo_key,
                            expires_in=ISSUE_PHOTO_URL_EXPIRES_SECONDS,
                        )
                        if issue.photo_key
                        else None
                    ),
                    photo_url_expires_in=(
                        ISSUE_PHOTO_URL_EXPIRES_SECONDS if issue.photo_key else None
                    ),
                    created_at=issue.created_at,
                )
                for issue in issues
            ],
            "allowed_actions": admin_allowed_actions(order),
        }
    )
