"""Payments: one per checkout group, confirmed only by asking the provider.

**Initiate** (``POST /payments/initiate``): the customer's checkout group,
locked, with every order still ``pending_payment``. An open payment
(``initiated``/``pending``) is handed out again instead of a second one.

**Webhook** (``POST /payments/webhooks/chapa``): every call is stored in
``payment_webhook_events``. A bad signature is 401; a good one is 200 at
once and ``process_webhook_event`` runs in Celery. Nothing in the body is
trusted: processing asks the provider (``verify``) and applies its answer.

**Applying a verification** (``apply_verification``) locks the group, then
the payment, then (through the state machine) the orders, then products:
the same order everywhere. A settled payment is left alone, so duplicate
webhooks and reconciliation runs are harmless.

- Success for exactly ``amount_santim`` ETB: ``succeeded``; orders still
  ``pending_payment`` become ``payment_confirmed``; an order already
  cancelled (by the customer, or a timeout) is never revived: its total is
  refunded instead (``request_refund``).
- Success for another amount (the provider's fee on top is fine): held in
  ``pending`` with ``amount_mismatch`` for manual review, an alert is logged
  (and sent to Sentry), nothing else changes.
- Failure: ``failed``; open orders are cancelled (``PAYMENT_FAILED``) and
  their tracked stock restored.

**Reconciliation** (``reconcile``, Celery beat): open payments older than
``RECONCILE_AFTER`` are verified again (a webhook may never come). Those
still open after ``PAYMENT_TIMEOUT`` are failed with ``PAYMENT_TIMEOUT``,
their orders cancelled and stock restored.

**Refunds** (``request_refund``) are recorded in the caller's transaction. A
provider with ``refunds_in_background`` (Chapa) is asked only after that
commits: ``send_refund`` (Celery) sends it at most once, then
``track_refunds`` (beat) and webhooks follow it until Chapa says it
succeeded or failed. A failed refund alerts the admins and is still owed: it
keeps its share of the payment and its ledger entries until an admin sends
the money by hand and marks it refunded.
"""

import json
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Final

import sentry_sdk
import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.pagination import Page, PageParams
from app.core.references import short_reference
from app.db.ids import uuid7
from app.modules.audit.dependencies import AdminActor
from app.modules.audit.errors import InvalidDateRange
from app.modules.audit.service import record_admin_action
from app.modules.idempotency import service as idempotency
from app.modules.ledger import service as ledger
from app.modules.orders import attention, event_types, state_machine
from app.modules.orders import repository as orders_repository
from app.modules.orders.models import (
    AttentionReason,
    CheckoutGroup,
    CheckoutGroupStatus,
    OrderStatus,
)
from app.modules.parcels import event_types as parcel_event_types
from app.modules.parcels import repository as parcels_repository
from app.modules.parcels import state_machine as parcel_state_machine
from app.modules.parcels.errors import ParcelNotFound
from app.modules.parcels.models import ParcelAttentionReason, ParcelOrder, ParcelStatus
from app.modules.payments import queue, repository
from app.modules.payments.errors import (
    CheckoutGroupNotFound,
    InvalidRefundStatus,
    InvalidWebhookSignature,
    NothingToPay,
    OrdersNotPayable,
    PaymentAlreadyClosed,
    PaymentNotFound,
    PaymentNotRefundable,
    PaymentProviderError,
    PaymentStillPending,
    RefundExceedsPayment,
    RefundNotFound,
)
from app.modules.payments.models import (
    CURRENCY_ETB,
    REASON_MAX_LENGTH,
    TX_REF_MAX_LENGTH,
    Payment,
    PaymentProviderName,
    PaymentStatus,
    PaymentWebhookEvent,
    Refund,
    RefundStatus,
)
from app.modules.payments.providers import (
    PaymentProvider,
    RefundResult,
    VerifiedStatus,
    VerifyResult,
    match_chapa_signature,
)
from app.modules.payments.schemas import (
    AdminPaymentOut,
    PaymentInitiateIn,
    PaymentInitiateOut,
    PaymentStatusOut,
    RefundMarkProcessedIn,
    RefundOut,
    ReturnTo,
    WebhookAckOut,
)
from app.modules.users.models import User

logger = structlog.get_logger(__name__)

IDEMPOTENCY_SCOPE = "payments.initiate"
RECONCILE_AFTER: Final = timedelta(minutes=3)
PAYMENT_TIMEOUT: Final = timedelta(minutes=30)
RECONCILE_BATCH_SIZE = 100
# The app polls the status every 3 s: the provider is asked less often.
VERIFY_WAITING_EVERY_SECONDS: Final = 5

REASON_PAYMENT_TIMEOUT = "PAYMENT_TIMEOUT"
REASON_PAYMENT_FAILED = "PAYMENT_FAILED"
REASON_PAID_AFTER_CANCELLATION = "PAID_AFTER_ORDER_CANCELLED"
REASON_CANCELLED_BY_CUSTOMER = "CANCELLED_BY_CUSTOMER"
# Another attempt of the same checkout succeeded first.
REASON_SUPERSEDED = "SUPERSEDED"
REASON_DUPLICATE_PAYMENT = "DUPLICATE_PAYMENT"

OPEN_STATUSES: Final = frozenset({PaymentStatus.INITIATED, PaymentStatus.PENDING})
# A checkout whose last attempt ended like this may start a new one.
RETRYABLE_STATUSES: Final = frozenset({PaymentStatus.FAILED, PaymentStatus.CANCELLED})
SETTLED_STATUSES: Final = frozenset(
    {PaymentStatus.SUCCEEDED, PaymentStatus.REFUNDED, PaymentStatus.PARTIALLY_REFUNDED}
)
REFUNDABLE_STATUSES: Final = frozenset({PaymentStatus.SUCCEEDED, PaymentStatus.PARTIALLY_REFUNDED})

WEBHOOK_HEADERS_KEPT = (
    "content-type",
    "user-agent",
    "chapa-signature",
    "x-chapa-signature",
    "x-forwarded-for",
    "x-request-id",
)


def new_tx_ref(payment_id: uuid.UUID) -> str:
    return short_reference("DP", payment_id)


def _is_final(payment: Payment) -> bool:
    return payment.status not in OPEN_STATUSES


def _status_out(payment: Payment) -> PaymentStatusOut:
    return PaymentStatusOut(
        payment_id=payment.id,
        checkout_group_id=payment.checkout_group_id,
        parcel_id=payment.parcel_id,
        provider=payment.provider,
        status=payment.status,
        is_final=_is_final(payment),
        amount_santim=payment.amount_santim,
        currency=payment.currency,
        paid_at=payment.paid_at,
        updated_at=payment.updated_at,
    )


def _initiate_out(payment: Payment) -> PaymentInitiateOut:
    if payment.checkout_url is None:  # every open payment has one
        raise RuntimeError("open payment without a checkout URL")
    return PaymentInitiateOut(
        payment_id=payment.id,
        checkout_group_id=payment.checkout_group_id,
        parcel_id=payment.parcel_id,
        provider=payment.provider,
        tx_ref=payment.tx_ref,
        status=payment.status,
        amount_santim=payment.amount_santim,
        currency=payment.currency,
        checkout_url=payment.checkout_url,
    )


# ---------------------------------------------------------------------------
# Initiate and status


async def initiate(
    session: AsyncSession,
    provider: PaymentProvider,
    customer: User,
    now: datetime,
    idempotency_key: str,
    data: PaymentInitiateIn,
) -> PaymentInitiateOut:
    claim = await idempotency.begin(
        session,
        user_id=customer.id,
        scope=IDEMPOTENCY_SCOPE,
        key=idempotency_key,
        # Not part of what is paid, so not of the key either.
        payload=data.model_dump(mode="json", exclude={"return_to"}),
        now=now,
    )
    if claim.replay is not None:
        return PaymentInitiateOut.model_validate(claim.replay)

    if data.parcel_id is not None:
        out = await _initiate_parcel(
            session, provider, customer, data.parcel_id, now, data.return_to
        )
        await idempotency.finish(session, claim, status=200, body=out.model_dump(mode="json"))
        return out

    # The group lock serializes concurrent initiations: at most one new attempt.
    group_id = data.checkout_group_id
    group = await repository.lock_group(session, group_id) if group_id else None
    if group is None or group.customer_id != customer.id:
        raise CheckoutGroupNotFound(details={"checkout_group_id": str(group_id)})
    payment = await repository.payment_for_group(session, group.id)
    if payment is not None and payment.status == PaymentStatus.SUCCEEDED:
        out = _initiate_out(payment)  # already paid (e.g. a late success): that payment
    else:
        out = await _initiate_unpaid(
            session, provider, customer, group, payment, now, data.return_to
        )
    await idempotency.finish(session, claim, status=200, body=out.model_dump(mode="json"))
    return out


async def _initiate_unpaid(
    session: AsyncSession,
    provider: PaymentProvider,
    customer: User,
    group: CheckoutGroup,
    payment: Payment | None,
    now: datetime,
    return_to: ReturnTo,
) -> PaymentInitiateOut:
    """Reuse the open attempt, or start one (a retry if the last attempt failed)."""
    orders = await repository.orders_of_group(session, group.id)
    if not orders or any(o.status != OrderStatus.PENDING_PAYMENT for o in orders):
        raise OrdersNotPayable(
            details={"order_statuses": {str(o.id): o.status.value for o in orders}}
        )
    if payment is None:
        if group.total_santim <= 0:
            raise NothingToPay()
        return await _create_payment(
            session, provider, customer, group.total_santim, return_to, group_id=group.id
        )
    if payment.status in OPEN_STATUSES:
        return _initiate_out(payment)  # reuse: never two active attempts
    if payment.status not in RETRYABLE_STATUSES or payment.amount_mismatch:
        raise PaymentAlreadyClosed(details={"status": payment.status.value})
    # A retry: the orders are still waiting, within the payment timeout.
    if any(o.created_at <= now - PAYMENT_TIMEOUT for o in orders):
        raise OrdersNotPayable(details={"reason": REASON_PAYMENT_TIMEOUT})
    # The provider may have taken the money after all: ask before charging again.
    result = await provider.verify(payment.tx_ref)
    payment = await apply_verification(session, provider, payment.id, result, now)
    if payment.status == PaymentStatus.SUCCEEDED:
        return _initiate_out(payment)
    if result.status == VerifiedStatus.PENDING or payment.amount_mismatch:
        raise PaymentStillPending(details={"payment_id": str(payment.id)})
    logger.info("payment.retry", previous_payment_id=str(payment.id))
    return await _create_payment(
        session, provider, customer, group.total_santim, return_to, group_id=group.id
    )


async def _initiate_parcel(
    session: AsyncSession,
    provider: PaymentProvider,
    sender: User,
    parcel_id: uuid.UUID,
    now: datetime,
    return_to: ReturnTo,
) -> PaymentInitiateOut:
    """Pay for a parcel: one payment per parcel, retried like a checkout's (FX8).

    The parcel lock serializes concurrent initiations. Its sender only (404
    ``PARCEL_NOT_FOUND`` otherwise); it must still be ``pending_payment`` (409
    ``ORDERS_NOT_PAYABLE``), and a retry only within ``PAYMENT_TIMEOUT``.
    """
    parcel = await parcels_repository.lock(session, parcel_id)
    if parcel is None or parcel.sender_user_id != sender.id:
        raise ParcelNotFound(details={"parcel_id": str(parcel_id)})
    payment = await repository.payment_for_parcel(session, parcel.id)
    if payment is not None and payment.status == PaymentStatus.SUCCEEDED:
        return _initiate_out(payment)
    if parcel.status != ParcelStatus.PENDING_PAYMENT:
        raise OrdersNotPayable(details={"parcel_status": parcel.status.value})
    if payment is None:
        return await _create_payment(
            session, provider, sender, parcel.total_santim, return_to, parcel_id=parcel.id
        )
    if payment.status in OPEN_STATUSES:
        return _initiate_out(payment)
    if payment.status not in RETRYABLE_STATUSES or payment.amount_mismatch:
        raise PaymentAlreadyClosed(details={"status": payment.status.value})
    if parcel.created_at <= now - PAYMENT_TIMEOUT:
        raise OrdersNotPayable(details={"reason": REASON_PAYMENT_TIMEOUT})
    result = await provider.verify(payment.tx_ref)
    payment = await apply_verification(session, provider, payment.id, result, now)
    if payment.status == PaymentStatus.SUCCEEDED:
        return _initiate_out(payment)
    if result.status == VerifiedStatus.PENDING or payment.amount_mismatch:
        raise PaymentStillPending(details={"payment_id": str(payment.id)})
    logger.info("payment.retry", previous_payment_id=str(payment.id))
    return await _create_payment(
        session, provider, sender, parcel.total_santim, return_to, parcel_id=parcel.id
    )


async def _create_payment(
    session: AsyncSession,
    provider: PaymentProvider,
    customer: User,
    amount_santim: int,
    return_to: ReturnTo,
    *,
    group_id: uuid.UUID | None = None,
    parcel_id: uuid.UUID | None = None,
) -> PaymentInitiateOut:
    payment_id = uuid7()
    payment = Payment(
        id=payment_id,
        checkout_group_id=group_id,
        parcel_id=parcel_id,
        provider=provider.name,
        tx_ref=new_tx_ref(payment_id),
        amount_santim=amount_santim,
        currency=CURRENCY_ETB,
        status=PaymentStatus.INITIATED,
    )
    # Not retried: if this fails nothing is saved and the next attempt uses a new tx_ref.
    result = await provider.initialize(payment, customer, to_app=return_to is ReturnTo.APP)
    payment.checkout_url = result.checkout_url
    payment.raw_init_response = result.raw
    await repository.add_payment(session, payment)
    logger.info("payment.initiated", payment_id=str(payment.id), provider=provider.name.value)
    return _initiate_out(payment)


async def get_status(
    session: AsyncSession, redis: Redis, customer: User, payment_id: uuid.UUID
) -> PaymentStatusOut:
    """Read only. While the payment is open, a worker also asks the provider about it.

    So the customer who comes back from paying does not wait for a webhook or
    for the reconciliation job.
    """
    payment = await repository.get_payment_for_customer(session, payment_id, customer.id)
    if payment is None:
        raise PaymentNotFound(details={"payment_id": str(payment_id)})
    if payment.status in OPEN_STATUSES and not payment.amount_mismatch:
        await _verify_soon(redis, payment.id)
    return _status_out(payment)


async def _verify_soon(redis: Redis, payment_id: uuid.UUID) -> None:
    """Queue a verification, at most one per payment every ``VERIFY_WAITING_EVERY_SECONDS``."""
    try:
        first = await redis.set(
            f"payments:verify:{payment_id}", "1", nx=True, ex=VERIFY_WAITING_EVERY_SECONDS
        )
    except RedisError as exc:
        logger.warning("payment.verify_not_queued", error=type(exc).__name__)
        return
    if first:
        queue.send(queue.VERIFY_PAYMENT_TASK, (str(payment_id),))


# ---------------------------------------------------------------------------
# Applying the provider's answer


def _alert_amount_mismatch(payment: Payment, result: VerifyResult) -> None:
    logger.error(
        "payment.amount_mismatch",
        payment_id=str(payment.id),
        tx_ref=payment.tx_ref,
        expected_santim=payment.amount_santim,
        received_santim=result.amount_santim,
        received_currency=result.currency,
    )
    sentry_sdk.capture_message(
        f"Payment amount mismatch: payment {payment.id} held for manual review", level="error"
    )


async def _close_orders(
    session: AsyncSession, group: CheckoutGroup, payment: Payment, reason: str
) -> None:
    """Cancel the group's orders still waiting for payment and put their stock back."""
    cancelled: list[uuid.UUID] = []
    for order in await repository.orders_of_group(session, group.id):
        if order.status == OrderStatus.PENDING_PAYMENT:
            await state_machine.transition(
                session,
                order.id,
                OrderStatus.CANCELLED,
                state_machine.Actor.system(),
                reason=reason,
                meta={"payment_id": str(payment.id), "tx_ref": payment.tx_ref},
            )
            cancelled.append(order.id)
    await repository.restore_stock(session, cancelled)
    group.status = CheckoutGroupStatus.CANCELLED
    await repository.save(session)


async def _close_parcel(
    session: AsyncSession, parcel: ParcelOrder, payment: Payment, reason: str
) -> None:
    """Cancel the parcel if it still waits for payment."""
    if parcel.status == ParcelStatus.PENDING_PAYMENT:
        await parcel_state_machine.transition(
            session,
            parcel.id,
            ParcelStatus.CANCELLED,
            state_machine.Actor.system(),
            reason=reason,
            meta={"payment_id": str(payment.id), "tx_ref": payment.tx_ref},
        )
    await repository.save(session)


type Target = CheckoutGroup | ParcelOrder


async def _lock_target(session: AsyncSession, payment: Payment) -> Target | None:
    """Lock what the payment pays for (a checkout group or a parcel): take it before the payment."""
    if payment.parcel_id is not None:
        return await parcels_repository.lock(session, payment.parcel_id)
    if payment.checkout_group_id is not None:
        return await repository.lock_group(session, payment.checkout_group_id)
    return None


async def _fail(
    session: AsyncSession,
    target: Target,
    payment: Payment,
    reason: str,
    *,
    close_orders: bool = True,
) -> None:
    """Fail the attempt. Without ``close_orders`` the orders (or parcel) wait for a retry."""
    payment.status = PaymentStatus.FAILED
    payment.failure_reason = reason
    if close_orders:
        if isinstance(target, ParcelOrder):
            await _close_parcel(session, target, payment, reason)
        else:
            await _close_orders(session, target, payment, reason)
    else:
        await repository.save(session)
    logger.info("payment.failed", payment_id=str(payment.id), reason=reason)


async def _hold_duplicate(session: AsyncSession, payment: Payment, paid_by: Payment) -> None:
    """A second attempt took money for an already paid checkout: hold it for a person."""
    payment.amount_mismatch = True
    payment.failure_reason = (
        f"{REASON_DUPLICATE_PAYMENT}: checkout already paid by payment {paid_by.id}"
    )[:REASON_MAX_LENGTH]
    await repository.save(session)
    logger.error("payment.duplicate_success", payment_id=str(payment.id), paid_by=str(paid_by.id))
    sentry_sdk.capture_message(
        f"Duplicate payment {payment.id} for an already paid checkout: held for manual review",
        level="error",
    )


async def _cancel_other_open_attempts(session: AsyncSession, payment: Payment) -> None:
    for other in await repository.other_payments_of_target(session, payment, tuple(OPEN_STATUSES)):
        if not other.amount_mismatch:
            other.status = PaymentStatus.CANCELLED
            other.failure_reason = REASON_SUPERSEDED
    await repository.save(session)


async def _succeed_parcel(
    session: AsyncSession,
    provider: PaymentProvider,
    parcel: ParcelOrder,
    payment: Payment,
    now: datetime,
) -> None:
    """The parcel is paid: it searches for a courier, or, if it was cancelled meanwhile
    (by the sender or the timeout), it is never revived and the sender is refunded."""
    await _cancel_other_open_attempts(session, payment)
    payment.status = PaymentStatus.SUCCEEDED
    payment.paid_at = now
    payment.failure_reason = None
    await repository.save(session)
    await ledger.record_parcel_capture(session, parcel, payment.id)
    if parcel.status == ParcelStatus.PENDING_PAYMENT:
        await parcel_state_machine.transition(
            session,
            parcel.id,
            ParcelStatus.SEARCHING_COURIER,
            state_machine.Actor.system(),
            meta={"payment_id": str(payment.id), "tx_ref": payment.tx_ref},
        )
    else:
        logger.warning(
            "payment.paid_after_cancellation",
            payment_id=str(payment.id),
            parcel_id=str(parcel.id),
            parcel_status=parcel.status.value,
        )
        await request_refund(
            session,
            provider,
            payment.id,
            amount_santim=parcel.total_santim,
            reason=REASON_PAID_AFTER_CANCELLATION,
            parcel_id=parcel.id,
            now=now,
        )
    logger.info("payment.succeeded", payment_id=str(payment.id), parcel_id=str(parcel.id))


async def _succeed(
    session: AsyncSession,
    provider: PaymentProvider,
    target: Target,
    payment: Payment,
    now: datetime,
) -> None:
    if isinstance(target, ParcelOrder):
        await _succeed_parcel(session, provider, target, payment, now)
        return
    group = target
    await _cancel_other_open_attempts(session, payment)
    payment.status = PaymentStatus.SUCCEEDED
    payment.paid_at = now
    payment.failure_reason = None
    await repository.save(session)
    meta = {"payment_id": str(payment.id), "tx_ref": payment.tx_ref}
    confirmed = 0
    to_refund = []
    for order in await repository.orders_of_group(session, group.id):
        # The money for every order arrived, including one refunded below.
        await ledger.record_capture(session, order, payment.id)
        if order.status == OrderStatus.PENDING_PAYMENT:
            await state_machine.transition(
                session,
                order.id,
                OrderStatus.PAYMENT_CONFIRMED,
                state_machine.Actor.system(),
                meta=meta,
            )
            confirmed += 1
        else:
            # Cancelled before the money arrived (by the customer or a timeout):
            # never revived. The customer gets this order's total back.
            to_refund.append(order)
    if confirmed:
        group.status = CheckoutGroupStatus.PAID
        await repository.save(session)
    for order in to_refund:
        logger.warning(
            "payment.paid_after_cancellation",
            payment_id=str(payment.id),
            order_id=str(order.id),
            order_status=order.status.value,
        )
        await request_refund(
            session,
            provider,
            payment.id,
            amount_santim=order.total_santim,
            reason=REASON_PAID_AFTER_CANCELLATION,
            order_id=order.id,
            now=now,
        )
    logger.info("payment.succeeded", payment_id=str(payment.id), orders_confirmed=confirmed)


async def apply_verification(
    session: AsyncSession,
    provider: PaymentProvider,
    payment_id: uuid.UUID,
    result: VerifyResult,
    now: datetime,
) -> Payment:
    """Apply the provider's answer to the payment, in the caller's transaction. Idempotent."""
    unlocked = await repository.get_payment(session, payment_id)
    if unlocked is None:
        raise PaymentNotFound(details={"payment_id": str(payment_id)})
    target = await _lock_target(session, unlocked)
    payment = await repository.lock_payment(session, payment_id)
    if target is None or payment is None:  # rows are never deleted
        raise PaymentNotFound(details={"payment_id": str(payment_id)})

    if payment.status in SETTLED_STATUSES or payment.amount_mismatch:
        return payment  # settled, or waiting for a person: nothing to do

    payment.raw_verify_response = result.raw
    payment.last_verified_at = now
    if result.provider_reference:
        payment.provider_reference = result.provider_reference[:128]

    match result.status:
        case VerifiedStatus.SUCCEEDED:
            if not result.pays(payment.amount_santim):
                if payment.status == PaymentStatus.INITIATED:
                    # A closed attempt stays closed: another may be the active one.
                    payment.status = PaymentStatus.PENDING
                payment.amount_mismatch = True
                payment.failure_reason = (
                    f"AMOUNT_MISMATCH: expected {payment.amount_santim} santim {CURRENCY_ETB}, "
                    f"provider reported {result.amount_santim} santim {result.currency}"
                )[:REASON_MAX_LENGTH]
                _alert_amount_mismatch(payment, result)
            elif paid_by := await repository.other_payments_of_target(
                session, payment, tuple(SETTLED_STATUSES)
            ):
                await _hold_duplicate(session, payment, paid_by[0])
            else:
                # Also after a timeout or failure: the money arrived, so record it;
                # _succeed refunds the orders (or parcel) closed meanwhile.
                await _succeed(session, provider, target, payment, now)
        case VerifiedStatus.FAILED:
            if payment.status in OPEN_STATUSES:
                # The orders keep waiting: the customer may retry until the timeout.
                await _fail(session, target, payment, REASON_PAYMENT_FAILED, close_orders=False)
        case VerifiedStatus.PENDING:
            if payment.status == PaymentStatus.INITIATED:
                payment.status = PaymentStatus.PENDING
        case VerifiedStatus.NOT_FOUND:
            pass
    await repository.save(session)
    return payment


async def verify_and_apply(
    session: AsyncSession, provider: PaymentProvider, payment: Payment, now: datetime
) -> Payment:
    """Ask the provider about the payment and apply the answer.

    The provider is called before any lock is taken. Settled payments and
    those held for review are not verified again.
    """
    if payment.status in SETTLED_STATUSES or payment.amount_mismatch:
        return payment
    result = await provider.verify(payment.tx_ref)
    return await apply_verification(session, provider, payment.id, result, now)


async def expire_if_stale(session: AsyncSession, payment_id: uuid.UUID, now: datetime) -> bool:
    """Fail a payment still open ``PAYMENT_TIMEOUT`` after it was created. True if it did."""
    unlocked = await repository.get_payment(session, payment_id)
    if unlocked is None:
        return False
    target = await _lock_target(session, unlocked)
    payment = await repository.lock_payment(session, payment_id)
    if (
        target is None
        or payment is None
        or payment.status not in OPEN_STATUSES
        or payment.amount_mismatch
        or payment.created_at > now - PAYMENT_TIMEOUT
    ):
        return False
    await _fail(session, target, payment, REASON_PAYMENT_TIMEOUT)
    return True


# ---------------------------------------------------------------------------
# For other modules that change a paid order or parcel


async def lock_payment_of_parcel(
    session: AsyncSession, parcel_id: uuid.UUID
) -> tuple[ParcelOrder | None, Payment | None]:
    """Lock the parcel, then its current payment (None if none), until the transaction ends.

    The lock order ``apply_verification`` uses: call it before changing a
    parcel whose money may move, so a payment update never deadlocks with it.
    """
    parcel = await parcels_repository.lock(session, parcel_id)
    if parcel is None:
        return None, None
    payment = await repository.payment_for_parcel(session, parcel_id)
    if payment is None:
        return parcel, None
    return parcel, await repository.lock_payment(session, payment.id)


async def cancel_open_parcel_payment(session: AsyncSession, payment: Payment | None) -> None:
    """The sender cancelled an unpaid parcel: its open payment is cancelled too.

    If the sender still pays on the provider's page, the verification records
    the money and refunds it (a cancelled payment is not settled).
    """
    if payment is not None and payment.status in OPEN_STATUSES:
        payment.status = PaymentStatus.CANCELLED
        payment.failure_reason = REASON_CANCELLED_BY_CUSTOMER
        await repository.save(session)
        logger.info("payment.cancelled_by_customer", payment_id=str(payment.id))


async def lock_payment_of_group(session: AsyncSession, group_id: uuid.UUID) -> Payment | None:
    """Lock the checkout group, then its payment (None if it has none), until the transaction ends.

    The lock order ``apply_verification`` uses: call this before locking any
    of the group's orders, so a payment update and an order change never
    deadlock.
    """
    if await repository.lock_group(session, group_id) is None:
        return None
    payment = await repository.payment_for_group(session, group_id)
    if payment is None:
        return None
    return await repository.lock_payment(session, payment.id)


async def restore_stock(session: AsyncSession, order_ids: list[uuid.UUID]) -> list[uuid.UUID]:
    """Put the orders' quantities back on tracked stock, at most once per order.

    Returns the ids restored by this call (already-restored orders are skipped).
    """
    return await repository.restore_stock(session, order_ids)


async def close_unpaid_group(
    session: AsyncSession, group_id: uuid.UUID, payment: Payment | None
) -> None:
    """After a customer cancels an unpaid order: once no order of the group still
    waits for payment, cancel the group's open payment and the group.

    Call with the group and payment locked (``lock_payment_of_group``). If the
    customer still pays on the provider's page, the webhook's verification
    records the money and refunds the cancelled orders (``_succeed``): a
    cancelled payment is not settled, so it is still applied.
    """
    orders = await repository.orders_of_group(session, group_id)
    if any(o.status == OrderStatus.PENDING_PAYMENT for o in orders):
        return
    if payment is not None and payment.status in OPEN_STATUSES:
        payment.status = PaymentStatus.CANCELLED
        payment.failure_reason = REASON_CANCELLED_BY_CUSTOMER
        logger.info("payment.cancelled_by_customer", payment_id=str(payment.id))
    group = await repository.lock_group(session, group_id)
    if group is not None and group.status == CheckoutGroupStatus.PENDING_PAYMENT:
        group.status = CheckoutGroupStatus.CANCELLED
    await repository.save(session)


# ---------------------------------------------------------------------------
# Refunds


async def request_refund(
    session: AsyncSession,
    provider: PaymentProvider,
    payment_id: uuid.UUID,
    *,
    amount_santim: int,
    reason: str,
    now: datetime,
    order_id: uuid.UUID | None = None,
    parcel_id: uuid.UUID | None = None,
) -> Refund:
    """Refund part or all of a succeeded payment, in the caller's transaction.

    Locks the payment. Refunds may add up to the payment's amount at most (409
    ``REFUND_EXCEEDS_PAYMENT``), failed ones included: that money is still
    owed. A provider with ``refunds_in_background`` is asked after this
    transaction commits (``send_refund``); the refund stays ``requested``.
    Others are asked here, once, never retried (a refund is not idempotent);
    an unclear answer leaves the refund ``manual_required``. The payment
    becomes ``refunded`` or ``partially_refunded`` as processed refunds add up.
    """
    payment = await repository.lock_payment(session, payment_id)
    if payment is None:
        raise PaymentNotFound(details={"payment_id": str(payment_id)})
    if payment.status not in REFUNDABLE_STATUSES:
        raise PaymentNotRefundable(details={"status": payment.status.value})
    existing = await repository.refunds_of_payment(session, payment.id)
    committed = sum(r.amount_santim for r in existing)
    refundable = payment.amount_santim - committed
    if amount_santim <= 0 or amount_santim > refundable:
        raise RefundExceedsPayment(
            details={"amount_santim": amount_santim, "refundable_santim": refundable}
        )

    refund = await repository.add_refund(
        session,
        Refund(
            payment_id=payment.id,
            order_id=order_id,
            parcel_id=parcel_id,
            amount_santim=amount_santim,
            reason=reason[:REASON_MAX_LENGTH],
            status=RefundStatus.REQUESTED,
        ),
    )
    if provider.name != payment.provider:
        refund.status = RefundStatus.MANUAL_REQUIRED
        refund.failure_reason = f"Paid with {payment.provider.value}; refund it there."
    elif provider.refunds_in_background:
        queue.after_commit(session, queue.SEND_REFUND_TASK, str(refund.id))
    else:
        refund.sent_at = now
        try:
            result = await provider.refund(
                payment, amount_santim, reference=refund_reference(refund.id), reason=refund.reason
            )
        except PaymentProviderError:
            # Unknown whether money moved: a person must check before anything else.
            refund.status = RefundStatus.MANUAL_REQUIRED
            refund.failure_reason = "The provider did not answer; check its dashboard."
        else:
            refund.status = result.status
            refund.provider_reference = result.provider_reference
            refund.provider_status = result.provider_status
            refund.failure_reason = result.failure_reason
            refund.raw_response = result.raw
    if refund.status == RefundStatus.PROCESSED:
        await _refund_processed(session, payment, refund, now)
    await repository.save(session)
    await _post_refund(session, payment, refund)
    if order_id is not None:
        await _record_refund_event(session, order_id, refund)
    if parcel_id is not None:
        await _record_parcel_refund_event(session, parcel_id, refund)
    logger.info(
        "refund.requested",
        refund_id=str(refund.id),
        payment_id=str(payment.id),
        status=refund.status.value,
    )
    return refund


def refund_reference(refund_id: uuid.UUID) -> str:
    """Our reference of the refund, sent to the provider; unique per refund."""
    return short_reference("RF", refund_id)


async def _refund_processed(
    session: AsyncSession, payment: Payment, refund: Refund, now: datetime
) -> None:
    """The customer has the money: settle the refund and its (locked) payment."""
    refund.status = RefundStatus.PROCESSED
    refund.processed_at = now
    await repository.save(session)
    processed = sum(
        r.amount_santim
        for r in await repository.refunds_of_payment(session, payment.id)
        if r.status == RefundStatus.PROCESSED
    )
    payment.status = (
        PaymentStatus.REFUNDED
        if processed >= payment.amount_santim
        else PaymentStatus.PARTIALLY_REFUNDED
    )


def _refund_failed(refund: Refund, reason: str) -> None:
    """Fail the refund and alert the admins: the customer is still owed the money."""
    refund.status = RefundStatus.FAILED
    refund.failure_reason = reason[:REASON_MAX_LENGTH]
    logger.error("refund.failed", refund_id=str(refund.id), payment_id=str(refund.payment_id))
    sentry_sdk.capture_message(
        f"Refund {refund.id} failed: refund the customer by hand (admin > Finance > Refunds)",
        level="error",
    )


# A refund still unsent this long after it was requested lost its task.
REFUND_RESEND_AFTER: Final = timedelta(minutes=2)
# A refund sent this long ago without the provider's reference: its answer was lost.
REFUND_ANSWER_LOST_AFTER: Final = timedelta(minutes=15)
REFUND_TRACK_BATCH_SIZE = 100
REFUND_UNCLEAR = (
    "Chapa's answer was lost: check in the Chapa dashboard whether it was sent before "
    "refunding by hand."
)


async def _lock_refund_and_payment(
    session: AsyncSession, refund_id: uuid.UUID
) -> tuple[Refund, Payment] | None:
    """Lock the payment, then the refund: the order every refund change uses."""
    unlocked = await repository.get_refund(session, refund_id)
    if unlocked is None:
        return None
    payment = await repository.lock_payment(session, unlocked.payment_id)
    refund = await repository.lock_refund(session, refund_id)
    return (refund, payment) if refund is not None and payment is not None else None


async def send_refund(
    sessionmaker: async_sessionmaker[AsyncSession],
    provider: PaymentProvider,
    refund_id: uuid.UUID,
    now: datetime,
) -> None:
    """Ask the provider for a ``requested`` refund, at most once.

    ``sent_at`` is committed before the call, so a redelivered task or a
    worker that died half way never sends it again. A refusal or no answer
    fails the refund and alerts the admins.
    """
    async with sessionmaker() as session:
        locked = await _lock_refund_and_payment(session, refund_id)
        if locked is None:
            return
        refund, payment = locked
        if refund.status != RefundStatus.REQUESTED or refund.sent_at is not None:
            return
        if payment.provider != provider.name:
            refund.status = RefundStatus.MANUAL_REQUIRED
            refund.failure_reason = f"Paid with {payment.provider.value}; refund it there."
            await repository.commit(session)
            return
        refund.sent_at = now
        await repository.commit(session)
    try:
        result = await provider.refund(
            payment,
            refund.amount_santim,
            reference=refund_reference(refund.id),
            reason=refund.reason,
        )
    except PaymentProviderError:
        result = RefundResult(status=RefundStatus.FAILED, failure_reason=REFUND_UNCLEAR)
    async with sessionmaker() as session:
        await _apply_refund_result(session, refund_id, result, now)
        await repository.commit(session)


async def _apply_refund_result(
    session: AsyncSession, refund_id: uuid.UUID, result: RefundResult, now: datetime
) -> None:
    """Record the provider's answer on a refund still ``requested``. Idempotent."""
    locked = await _lock_refund_and_payment(session, refund_id)
    if locked is None:
        return
    refund, payment = locked
    if refund.status != RefundStatus.REQUESTED:
        return
    refund.last_checked_at = now
    refund.raw_response = result.raw
    if result.provider_status:
        refund.provider_status = result.provider_status[:32]
    if result.provider_reference:
        refund.provider_reference = result.provider_reference[:128]
    if result.status == RefundStatus.PROCESSED:
        await _refund_processed(session, payment, refund, now)
    elif result.status == RefundStatus.FAILED:
        _refund_failed(refund, result.failure_reason or "The provider refused the refund.")
    await repository.save(session)
    logger.info(
        "refund.updated",
        refund_id=str(refund.id),
        status=refund.status.value,
        provider_status=refund.provider_status,
    )


async def track_refund(
    sessionmaker: async_sessionmaker[AsyncSession],
    provider: PaymentProvider,
    refund_id: uuid.UUID,
    now: datetime,
) -> None:
    """Move one ``requested`` refund on: send it, ask about it, or give up on a lost answer."""
    async with sessionmaker() as session:
        refund = await repository.get_refund(session, refund_id)
    if refund is None or refund.status != RefundStatus.REQUESTED:
        return
    if refund.sent_at is None:
        await send_refund(sessionmaker, provider, refund_id, now)
        return
    if refund.provider_reference is not None:
        result = await provider.verify_refund(refund.provider_reference)
    elif refund.sent_at <= now - REFUND_ANSWER_LOST_AFTER:
        result = RefundResult(status=RefundStatus.FAILED, failure_reason=REFUND_UNCLEAR)
    else:
        return
    async with sessionmaker() as session:
        await _apply_refund_result(session, refund_id, result, now)
        await repository.commit(session)


async def track_refunds(
    sessionmaker: async_sessionmaker[AsyncSession], provider: PaymentProvider, now: datetime
) -> None:
    """Beat, every 10 min: ``track_refund`` for every refund the provider still works on."""
    if not provider.refunds_in_background:
        return
    async with sessionmaker() as session:
        ids = await repository.refund_ids_to_track(
            session, provider.name, now - REFUND_RESEND_AFTER, REFUND_TRACK_BATCH_SIZE
        )
    errors = 0
    for refund_id in ids:
        try:
            await track_refund(sessionmaker, provider, refund_id, now)
        except PaymentProviderError:
            errors += 1
            logger.warning("refund.track_failed", refund_id=str(refund_id))
        except Exception:
            errors += 1
            logger.exception("refund.track_failed", refund_id=str(refund_id))
    logger.info("refund.track", checked=len(ids), errors=errors)


async def _post_refund(session: AsyncSession, payment: Payment, refund: Refund) -> None:
    """The refund's ledger entries: the platform owes the money from the request on.

    Whatever the refund's status: the provider or an admin will send it.
    """
    if payment.parcel_id is not None:
        parcel = await parcels_repository.get(session, payment.parcel_id)
        if parcel is None:  # parcels are never deleted
            raise PaymentNotFound(details={"payment_id": str(payment.id)})
        await ledger.record_refund(
            session,
            refund_id=refund.id,
            payment_id=payment.id,
            amount_santim=refund.amount_santim,
            customer_id=parcel.sender_user_id,
            order=None,
            parcel_id=parcel.id,
        )
        return
    order = (
        await orders_repository.get_order(session, refund.order_id)
        if refund.order_id is not None
        else None
    )
    customer_id = (
        order.customer_id
        if order is not None
        else await repository.customer_of_group(session, payment.checkout_group_id)
        if payment.checkout_group_id is not None
        else None
    )
    if customer_id is None:  # groups are never deleted
        raise PaymentNotFound(details={"payment_id": str(payment.id)})
    await ledger.record_refund(
        session,
        refund_id=refund.id,
        payment_id=payment.id,
        amount_santim=refund.amount_santim,
        customer_id=customer_id,
        order=order,
    )


async def _record_refund_event(session: AsyncSession, order_id: uuid.UUID, refund: Refund) -> None:
    """``order.refund_requested``: tells the customer (push and WebSocket) money is coming back."""
    order = await orders_repository.get_order(session, order_id)
    if order is None:  # orders are never deleted
        return
    await state_machine.record_event(
        session,
        order,
        event_types.REFUND_REQUESTED,
        state_machine.Actor.system(),
        {
            "refund_id": str(refund.id),
            "amount_santim": refund.amount_santim,
            "refund_status": refund.status.value,
        },
    )


async def _record_parcel_refund_event(
    session: AsyncSession, parcel_id: uuid.UUID, refund: Refund
) -> None:
    """``parcel.refund_requested``: tells the sender money is coming back."""
    parcel = await parcels_repository.get(session, parcel_id)
    if parcel is None:  # never deleted
        return
    await parcel_state_machine.record_event(
        session,
        parcel,
        parcel_event_types.REFUND_REQUESTED,
        state_machine.Actor.system(),
        {
            "refund_id": str(refund.id),
            "amount_santim": refund.amount_santim,
            "refund_status": refund.status.value,
        },
    )


def _refund_out(refund: Refund) -> RefundOut:
    return RefundOut(
        id=refund.id,
        payment_id=refund.payment_id,
        order_id=refund.order_id,
        parcel_id=refund.parcel_id,
        amount_santim=refund.amount_santim,
        reason=refund.reason,
        status=refund.status,
        provider_reference=refund.provider_reference,
        provider_status=refund.provider_status,
        failure_reason=refund.failure_reason,
        processed_at=refund.processed_at,
        created_at=refund.created_at,
    )


async def list_refunds(
    session: AsyncSession, status: RefundStatus | None, page: PageParams
) -> Page[RefundOut]:
    rows = await repository.list_refunds(
        session, status, limit=page.fetch_limit, offset=page.offset
    )
    return page.build([_refund_out(r) for r in rows])


BY_HAND_REFUND_STATUSES: Final = frozenset({RefundStatus.MANUAL_REQUIRED, RefundStatus.FAILED})
MARK_REFUNDED_IDEMPOTENCY_SCOPE = "refunds.mark_refunded"
REFUND_AUDIT_ENTITY_TYPE = "refund"


def _refund_snapshot(refund: Refund) -> dict[str, object]:
    return {
        "status": refund.status.value,
        "provider_reference": refund.provider_reference,
        "processed_at": refund.processed_at.isoformat() if refund.processed_at else None,
    }


async def mark_refund_processed(
    session: AsyncSession,
    actor: AdminActor,
    refund_id: uuid.UUID,
    data: RefundMarkProcessedIn,
    now: datetime,
    idempotency_key: str,
) -> RefundOut:
    """Record that an admin sent a ``manual_required`` or ``failed`` refund by hand. Audited.

    The ledger already holds the refund (it was posted when requested); only
    the refund and its payment's status change. Locks the payment, then the
    refund, like ``request_refund``.
    """
    claim = await idempotency.begin(
        session,
        user_id=actor.user.id,
        scope=MARK_REFUNDED_IDEMPOTENCY_SCOPE,
        key=idempotency_key,
        payload={"refund_id": str(refund_id), **data.model_dump(mode="json")},
        now=now,
    )
    if claim.replay is not None:
        return RefundOut.model_validate(claim.replay)
    locked = await _lock_refund_and_payment(session, refund_id)
    if locked is None:
        raise RefundNotFound(details={"refund_id": str(refund_id)})
    refund, payment = locked
    if refund.status not in BY_HAND_REFUND_STATUSES:
        raise InvalidRefundStatus(details={"status": refund.status.value})
    before = _refund_snapshot(refund)
    refund.provider_reference = data.provider_reference
    await _refund_processed(session, payment, refund, now)
    await repository.save(session)
    await record_admin_action(
        session,
        actor,
        action="refund.mark_refunded",
        entity_type=REFUND_AUDIT_ENTITY_TYPE,
        entity_id=refund.id,
        before=before,
        after={**_refund_snapshot(refund), "note": data.note},
    )
    logger.info("refund.marked_refunded", refund_id=str(refund.id), payment_id=str(payment.id))
    out = _refund_out(refund)
    await idempotency.finish(session, claim, status=200, body=out.model_dump(mode="json"))
    return out


async def list_payments_for_admin(
    session: AsyncSession,
    page: PageParams,
    *,
    status: PaymentStatus | None,
    provider: PaymentProviderName | None,
    q: str | None,
    from_date: date | None,
    to_date: date | None,
) -> Page[AdminPaymentOut]:
    """``from_date`` / ``to_date``: local days (Africa/Addis_Ababa), inclusive."""
    if from_date and to_date and from_date > to_date:
        raise InvalidDateRange()
    rows = await repository.list_payments(
        session,
        status=status,
        provider=provider,
        q=q,
        created_from=ledger.local_range_utc(from_date, from_date)[0] if from_date else None,
        created_before=ledger.local_range_utc(to_date, to_date)[1] if to_date else None,
        limit=page.fetch_limit,
        offset=page.offset,
    )
    return page.build(
        [
            AdminPaymentOut(
                id=payment.id,
                checkout_group_id=group.id,
                customer_id=group.customer_id,
                customer_name=customer_name,
                order_short_codes=sorted(codes),
                provider=payment.provider,
                status=payment.status,
                tx_ref=payment.tx_ref,
                provider_reference=payment.provider_reference,
                amount_santim=payment.amount_santim,
                refunded_santim=refunded,
                amount_mismatch=payment.amount_mismatch,
                failure_reason=payment.failure_reason,
                paid_at=payment.paid_at,
                created_at=payment.created_at,
            )
            for payment, group, customer_name, codes, refunded in rows
        ]
    )


# ---------------------------------------------------------------------------
# Webhooks


def _json_object(body: bytes | str) -> dict[str, Any]:
    try:
        data = json.loads(body)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _tx_ref_from(body: bytes) -> str | None:
    tx_ref = _json_object(body).get("merchant_reference")
    if isinstance(tx_ref, str) and 0 < len(tx_ref) <= TX_REF_MAX_LENGTH:
        return tx_ref
    return None


async def receive_chapa_webhook(
    session: AsyncSession, settings: Settings, body: bytes, headers: Mapping[str, str]
) -> WebhookAckOut:
    """Store the call; 401 for a bad signature, else queue processing and answer at once."""
    lowered = {k.lower(): v for k, v in headers.items()}
    secret = settings.chapa_webhook_secret
    matched = match_chapa_signature(secret.get_secret_value(), body, lowered) if secret else None
    kept = {k: lowered[k] for k in WEBHOOK_HEADERS_KEPT if k in lowered}
    if matched and matched.endswith(":secret"):
        # The same on every call: whoever reads it could sign webhooks. Never stored.
        kept[matched.removesuffix(":secret")] = "[secret-only signature]"
    tx_ref = _tx_ref_from(body)
    payment = await repository.get_payment_by_tx_ref(session, tx_ref) if tx_ref else None
    event = await repository.add_webhook_event(
        session,
        PaymentWebhookEvent(
            provider=PaymentProviderName.CHAPA,
            tx_ref=tx_ref,
            payment_id=payment.id if payment else None,
            raw_body=body.decode("utf-8", errors="replace"),
            headers=kept,
            signature_valid=matched is not None,
        ),
    )
    if matched is None:
        # Kept for investigation, then refused.
        await repository.commit(session)
        logger.warning("payment.webhook_signature_invalid", event_id=str(event.id))
        raise InvalidWebhookSignature()
    logger.info("payment.webhook_received", event_id=str(event.id), signature=matched)
    queue.after_commit(session, queue.PROCESS_WEBHOOK_TASK, str(event.id))
    return WebhookAckOut()


# ---------------------------------------------------------------------------
# Background work (Celery tasks call these with their own sessionmaker)


async def process_webhook_event(
    sessionmaker: async_sessionmaker[AsyncSession],
    provider: PaymentProvider,
    event_id: uuid.UUID,
    now: datetime,
) -> None:
    """Verify what the event is about with the provider and apply the answer, once.

    A refund event asks about the payment's refunds; any other about the
    payment itself.
    The event row is locked, so two workers never process it together.
    ``PaymentProviderError`` propagates (the task retries); the event then
    stays unprocessed.
    """
    async with sessionmaker() as session:
        event = await repository.lock_webhook_event(session, event_id)
        if event is None or event.processed or not event.signature_valid:
            return
        data = _json_object(event.raw_body)
        payment = (
            await repository.get_payment_by_tx_ref(session, event.tx_ref) if event.tx_ref else None
        )
        if payment is not None:
            event.payment_id = payment.id
        if _is_refund_event(data):
            event.note = await _process_refund_event(session, provider, payment, now)
        elif data.get("webhook_type") == "payout":
            # Whatever it says, the worker asks Chapa about that payout.
            queue.after_commit(session, queue.CHECK_PAYOUT_TASK, event.tx_ref or "")
        elif payment is None:
            event.note = "No payment has this tx_ref."
        else:
            await verify_and_apply(session, provider, payment, now)
        event.processed = True
        event.processed_at = now
        await repository.commit(session)


def _is_refund_event(data: dict[str, Any]) -> bool:
    # Their event names start with "payment." too: payment.partially_refunded, ...
    return data.get("webhook_type") == "refund" or str(data.get("event")).endswith("_refunded")


async def _process_refund_event(
    session: AsyncSession,
    provider: PaymentProvider,
    payment: Payment | None,
    now: datetime,
) -> str | None:
    """Ask the provider about the refunds the event may be about. Returns a note, if any.

    The event does not say which refund it means, so every refund of the
    payment still under way is asked about. Money sent back that we have no
    refund for (made in Chapa's dashboard, for example) is an alert.
    """
    if payment is None:
        return "No payment has this tx_ref."
    refunds = await repository.refunds_of_payment(session, payment.id)
    if not refunds:
        logger.error("payment.unknown_refund", payment_id=str(payment.id))
        sentry_sdk.capture_message(
            f"Chapa reports money sent back for payment {payment.id}, which has no refund here",
            level="error",
        )
        return "Refunded at Chapa without a refund here: check the Chapa dashboard."
    for refund in refunds:
        if refund.status == RefundStatus.REQUESTED and refund.provider_reference is not None:
            result = await provider.verify_refund(refund.provider_reference)
            await _apply_refund_result(session, refund.id, result, now)
    return None


async def verify_payment(
    sessionmaker: async_sessionmaker[AsyncSession],
    provider: PaymentProvider,
    payment_id: uuid.UUID,
    now: datetime,
) -> PaymentStatus | None:
    async with sessionmaker() as session:
        payment = await repository.get_payment(session, payment_id)
        if payment is None:
            return None
        payment = await verify_and_apply(session, provider, payment, now)
        status = payment.status
        await repository.commit(session)
    return status


async def check_waiting_payment(
    sessionmaker: async_sessionmaker[AsyncSession],
    provider: PaymentProvider,
    payment_id: uuid.UUID,
    now: datetime,
) -> None:
    """``verify_payment`` for a customer who is waiting; the next poll or job tries again."""
    try:
        await verify_payment(sessionmaker, provider, payment_id, now)
    except PaymentProviderError:
        logger.warning("payment.waiting_verify_failed", payment_id=str(payment_id))


@dataclass(frozen=True)
class ReconcileReport:
    verified: int = 0
    expired: int = 0
    errors: int = 0


async def reconcile(
    sessionmaker: async_sessionmaker[AsyncSession], provider: PaymentProvider, now: datetime
) -> ReconcileReport:
    """Verify open payments older than ``RECONCILE_AFTER``; expire those past ``PAYMENT_TIMEOUT``.

    One transaction per payment. A payment the provider could not be asked
    about this run is not expired: its money may have arrived.
    """
    async with sessionmaker() as session:
        ids = await repository.stale_open_payment_ids(
            session, now - RECONCILE_AFTER, RECONCILE_BATCH_SIZE
        )
    verified = expired = errors = 0
    for payment_id in ids:
        try:
            await verify_payment(sessionmaker, provider, payment_id, now)
        except PaymentProviderError:
            logger.warning("payment.reconcile_verify_failed", payment_id=str(payment_id))
            errors += 1
            continue
        verified += 1
        async with sessionmaker() as session:
            if await expire_if_stale(session, payment_id, now):
                expired += 1
            await repository.commit(session)
    return ReconcileReport(verified=verified, expired=expired, errors=errors)


# ---------------------------------------------------------------------------
# Safety sweeps (Celery beat): catch what a lost timer or webhook left behind

SWEEP_BATCH_SIZE = 100
# Payments closed without the provider's final word are asked again this long.
LATE_SUCCESS_WINDOW: Final = timedelta(hours=24)
RECHECK_REASONS: Final = (REASON_PAYMENT_TIMEOUT, REASON_CANCELLED_BY_CUSTOMER)


async def expire_unpaid_group(session: AsyncSession, group_id: uuid.UUID, now: datetime) -> bool:
    """Cancel the group's orders still ``pending_payment`` ``PAYMENT_TIMEOUT`` after placing.

    With ``PAYMENT_TIMEOUT``, stock restored, whether a payment was started or
    not; an open payment fails with the same reason. Locks the group, its
    payment, then each order (the payments lock order). True if it cancelled
    any. A payment held for review (``amount_mismatch``) is left to a person.
    """
    group = await repository.lock_group(session, group_id)
    if group is None:
        return False
    payment = await repository.payment_for_group(session, group_id)
    if payment is not None:
        payment = await repository.lock_payment(session, payment.id)
    if payment is not None and payment.amount_mismatch:
        return False
    cutoff = now - PAYMENT_TIMEOUT
    stale = [
        o
        for o in await repository.orders_of_group(session, group_id)
        if o.status == OrderStatus.PENDING_PAYMENT and o.created_at <= cutoff
    ]
    if not stale:
        return False
    if payment is not None and payment.status in OPEN_STATUSES:
        await _fail(session, group, payment, REASON_PAYMENT_TIMEOUT)
        return True
    meta = {"payment_id": str(payment.id)} if payment is not None else {}
    for order in stale:
        await state_machine.transition(
            session,
            order.id,
            OrderStatus.CANCELLED,
            state_machine.Actor.system(),
            reason=REASON_PAYMENT_TIMEOUT,
            meta=meta,
        )
    await repository.restore_stock(session, [o.id for o in stale])
    remaining = await repository.orders_of_group(session, group_id)
    if not any(o.status == OrderStatus.PENDING_PAYMENT for o in remaining):
        group.status = CheckoutGroupStatus.CANCELLED
    await repository.save(session)
    return True


async def sweep_unpaid_orders(
    sessionmaker: async_sessionmaker[AsyncSession], provider: PaymentProvider, now: datetime
) -> int:
    """Beat, every 2 min: cancel ``pending_payment`` orders older than 30 min.

    Returns the number of checkout groups closed.

    A started payment is verified first, so money that did arrive confirms the
    orders instead; if the provider cannot be asked, the orders are cancelled
    anyway and ``recheck_closed_payments`` catches a late success.
    One transaction per checkout group; running it again changes nothing.
    """
    async with sessionmaker() as session:
        group_ids = await repository.stale_unpaid_group_ids(
            session, now - PAYMENT_TIMEOUT, SWEEP_BATCH_SIZE
        )
    expired = errors = 0
    for group_id in group_ids:
        try:
            async with sessionmaker() as session:
                payment = await repository.payment_for_group(session, group_id)
                if payment is not None and payment.status in OPEN_STATUSES:
                    try:
                        await verify_and_apply(session, provider, payment, now)
                    except PaymentProviderError:
                        logger.warning("payment.sweep_verify_failed", payment_id=str(payment.id))
                if await expire_unpaid_group(session, group_id, now):
                    expired += 1
                await repository.commit(session)
        except Exception:
            errors += 1
            logger.exception("payment.sweep_unpaid_group_failed", group_id=str(group_id))
    async with sessionmaker() as session:
        parcel_ids = await parcels_repository.stale_unpaid_ids(
            session, now - PAYMENT_TIMEOUT, SWEEP_BATCH_SIZE
        )
    for parcel_id in parcel_ids:
        try:
            async with sessionmaker() as session:
                payment = await repository.payment_for_parcel(session, parcel_id)
                if payment is not None and payment.status in OPEN_STATUSES:
                    try:
                        await verify_and_apply(session, provider, payment, now)
                    except PaymentProviderError:
                        logger.warning("payment.sweep_verify_failed", payment_id=str(payment.id))
                if await expire_unpaid_parcel(session, parcel_id, now):
                    expired += 1
                await repository.commit(session)
        except Exception:
            errors += 1
            logger.exception("payment.sweep_unpaid_parcel_failed", parcel_id=str(parcel_id))
    logger.info(
        "payment.sweep_unpaid_orders",
        candidates=len(group_ids) + len(parcel_ids),
        expired=expired,
        errors=errors,
    )
    return expired


async def expire_unpaid_parcel(session: AsyncSession, parcel_id: uuid.UUID, now: datetime) -> bool:
    """Cancel the parcel if still ``pending_payment`` ``PAYMENT_TIMEOUT`` after it was created.

    With ``PAYMENT_TIMEOUT``; an open payment fails with the same reason. Locks
    the parcel, then its payment. A payment held for review is left to a person.
    """
    parcel, payment = await lock_payment_of_parcel(session, parcel_id)
    if (
        parcel is None
        or parcel.status != ParcelStatus.PENDING_PAYMENT
        or parcel.created_at > now - PAYMENT_TIMEOUT
        or (payment is not None and payment.amount_mismatch)
    ):
        return False
    if payment is not None and payment.status in OPEN_STATUSES:
        await _fail(session, parcel, payment, REASON_PAYMENT_TIMEOUT)
        return True
    meta = {"payment_id": str(payment.id)} if payment is not None else {}
    await parcel_state_machine.transition(
        session,
        parcel.id,
        ParcelStatus.CANCELLED,
        state_machine.Actor.system(),
        reason=REASON_PAYMENT_TIMEOUT,
        meta=meta,
    )
    return True


async def _flag_late_payment(session: AsyncSession, payment: Payment, now: datetime) -> None:
    """Admin alert: Sentry, an error log, and each order of the group flagged for attention."""
    logger.error("payment.late_success_refunded", payment_id=str(payment.id), tx_ref=payment.tx_ref)
    sentry_sdk.capture_message(
        f"Late payment success on closed payment {payment.id}: orders refunded, not revived",
        level="error",
    )
    if payment.parcel_id is not None:
        parcel = await parcels_repository.lock(session, payment.parcel_id)
        if parcel is not None:
            await parcel_state_machine.flag(
                session,
                parcel,
                ParcelAttentionReason.PAYMENT_MISMATCH.value,
                state_machine.Actor.system(),
                now,
                {"payment_id": str(payment.id)},
            )
        return
    if payment.checkout_group_id is None:
        return
    for unlocked in await repository.orders_of_group(session, payment.checkout_group_id):
        order = await orders_repository.lock_order(session, unlocked.id)
        if order is not None and order.status != OrderStatus.PAYMENT_CONFIRMED:
            await attention.flag(
                session,
                order,
                AttentionReason.PAYMENT_MISMATCH,
                state_machine.Actor.system(),
                now,
                {"payment_id": str(payment.id)},
            )


async def recheck_closed_payments(
    sessionmaker: async_sessionmaker[AsyncSession], provider: PaymentProvider, now: datetime
) -> int:
    """Beat, every 10 min: ask the provider again about payments we closed without its answer.

    Payments failed by ``PAYMENT_TIMEOUT`` (or cancelled with their orders by
    the customer) in the last 24 h. A late success is recorded and every
    order it paid for is refunded (``apply_verification``: closed orders are
    never revived), and admins are alerted. Returns the late successes found.
    """
    async with sessionmaker() as session:
        ids = await repository.closed_payment_ids_to_recheck(
            session, RECHECK_REASONS, now - LATE_SUCCESS_WINDOW, SWEEP_BATCH_SIZE
        )
    late = errors = 0
    for payment_id in ids:
        try:
            async with sessionmaker() as session:
                payment = await repository.get_payment(session, payment_id)
                if payment is None:
                    continue
                result = await provider.verify(payment.tx_ref)
                if result.status != VerifiedStatus.SUCCEEDED:
                    continue
                payment = await apply_verification(session, provider, payment.id, result, now)
                if payment.status in SETTLED_STATUSES or payment.amount_mismatch:
                    late += 1
                    await _flag_late_payment(session, payment, now)
                await repository.commit(session)
        except PaymentProviderError:
            errors += 1
            logger.warning("payment.recheck_verify_failed", payment_id=str(payment_id))
        except Exception:
            errors += 1
            logger.exception("payment.recheck_failed", payment_id=str(payment_id))
    logger.info("payment.recheck_closed", checked=len(ids), late_successes=late, errors=errors)
    return late
