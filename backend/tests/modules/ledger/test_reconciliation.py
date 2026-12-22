"""Reconciliation: 50 random orders and 30 random parcels through the real services, then the
books must add up.

Each order gets random prices and one random fate. The money moves only
through the payments, orders and payouts services (never by writing ledger
rows here). Expected balances are computed independently, from the order's
prices and its fate alone, and must equal the ledger's; every event and the
whole ledger must sum to zero, and the database's own balance check must pass.
"""

import random
import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import StrEnum

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.storage import InMemoryStorage
from app.modules.addresses.repository import point
from app.modules.audit.dependencies import AdminActor
from app.modules.couriers import repository as couriers_repository
from app.modules.couriers.models import CourierStatus
from app.modules.dispatch.parcel_jobs import PARCEL_JOBS
from app.modules.ledger.models import LedgerEntry
from app.modules.orders import service as orders_service
from app.modules.orders.models import Order, SettlementChoice
from app.modules.orders.schemas import (
    AdminCancelIn,
    AdminFailIn,
    CancelIn,
    MerchantRejectIn,
    RefundChoice,
    RejectReasonCode,
    SettlementIn,
)
from app.modules.orders.state_machine import Actor
from app.modules.parcels import codes as parcel_codes
from app.modules.parcels import flow as parcel_flow
from app.modules.parcels import repository as parcels_repository
from app.modules.parcels.codes import CodeKind
from app.modules.parcels.models import (
    ParcelOrder,
    ParcelSettlementChoice,
    ParcelSize,
    ParcelStatus,
    RefusalReason,
)
from app.modules.parcels.repository import FINAL_STATUSES as FINAL_PARCEL_STATUSES
from app.modules.parcels.schemas import (
    AdminParcelFailIn,
    AdminParcelReasonIn,
    AdminParcelRefundIn,
    ParcelCancelIn,
    ParcelDeliverIn,
    ParcelSettlementIn,
    PickedUpIn,
    RefuseIn,
)
from app.modules.parcels.service import new_short_code
from app.modules.payments import repository as payments_repository
from app.modules.payments import service as payments_service
from app.modules.payments.models import Payment, PaymentProviderName, PaymentStatus
from app.modules.payments.providers import FakeProvider, VerifiedStatus, VerifyResult
from app.modules.payouts import service as payouts_service
from app.modules.payouts.models import PayoutMethod, PayoutPartyType
from app.modules.payouts.schemas import PayoutCreateIn, PayoutMarkPaidIn
from app.modules.uploads.models import UploadPurpose
from app.modules.users.models import User, UserRole
from tests.factories import make_user_factory
from tests.modules.catalog.helpers import ADAMA, insert_merchant
from tests.modules.couriers.helpers import confirmed_upload, insert_courier
from tests.modules.ledger.helpers import (
    Prices,
    balances,
    check_balanced_now,
    deliver,
    insert_priced_order,
    pay,
)
from tests.modules.parcels.helpers import set_parcel_settings

ORDER_COUNT = 50
SEED = 20261213


class Fate(StrEnum):
    DELIVERED = "delivered"
    DELIVERED_FULL_REFUND = "delivered_full_refund"
    DELIVERED_PARTIAL_REFUND = "delivered_partial_refund"
    REJECTED = "rejected"  # by the merchant: full refund
    ADMIN_CANCEL_FULL = "admin_cancel_full"
    ADMIN_CANCEL_PARTIAL = "admin_cancel_partial"
    ADMIN_CANCEL_NONE = "admin_cancel_none"
    ADMIN_FAIL = "admin_fail"  # paid, before pickup, no refund
    PAID_AFTER_CUSTOMER_CANCEL = "paid_after_customer_cancel"
    PAYMENT_FAILED = "payment_failed"


@dataclass
class Simulated:
    order: Order
    prices: Prices
    fate: Fate
    customer: User
    merchant_id: object
    courier_id: object
    refund: int = 0  # for partial refunds
    settlement: SettlementChoice | None = None  # for partial / no refund cancels and fails


def settlement_in(choice: SettlementChoice | None) -> SettlementIn | None:
    return SettlementIn(choice=choice, reason="Policy") if choice is not None else None


def random_prices(rng: random.Random) -> Prices:
    subtotal = rng.randint(5_000, 200_000)
    delivery_fee = rng.randint(2_000, 15_000)
    return Prices(
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        service_fee=rng.randint(0, 2_000),
        discount=rng.choice([0, 0, rng.randint(1, subtotal // 4)]),
        commission=subtotal * rng.randint(5, 20) // 100,
        courier_earning=rng.randint(delivery_fee // 2, delivery_fee),
    )


def expected_balances(orders: list[Simulated], payouts: dict[str, int]) -> dict[str, int]:
    """Who holds what, from prices and fates alone (no ledger code involved).

    The gateway is the platform's cash: minus what customers paid in, plus
    what went back out.
    """
    out: dict[str, int] = defaultdict(int)
    for s in orders:
        p = s.prices
        merchant = f"merchant:{s.merchant_id}"
        courier = f"courier:{s.courier_id}"
        platform_share = p.commission + p.delivery_fee - p.courier_earning + p.service_fee
        platform_share -= p.discount
        match s.fate:
            case Fate.PAYMENT_FAILED:
                pass
            case Fate.DELIVERED:
                out["payment_gateway"] -= p.total
                out[merchant] += p.subtotal - p.commission
                out[courier] += p.courier_earning
                out["platform"] += platform_share
            case Fate.DELIVERED_FULL_REFUND:
                pass  # in and straight back out; every share reversed
            case Fate.DELIVERED_PARTIAL_REFUND:
                out["payment_gateway"] += -p.total + s.refund
                out[merchant] += p.subtotal - p.commission
                out[courier] += p.courier_earning
                out["platform"] += platform_share - s.refund
            case Fate.REJECTED | Fate.ADMIN_CANCEL_FULL | Fate.PAID_AFTER_CUSTOMER_CANCEL:
                pass  # in and straight back out
            case Fate.ADMIN_CANCEL_PARTIAL | Fate.ADMIN_CANCEL_NONE | Fate.ADMIN_FAIL:
                # The customer keeps nothing: what was not refunded is settled.
                kept = p.total - s.refund
                out["payment_gateway"] -= kept
                if s.settlement == SettlementChoice.RETAIN_PLATFORM:
                    out["platform"] += kept
                else:  # compensate_merchant, before pickup: no courier fee
                    out[merchant] += p.subtotal - p.commission
                    out["platform"] += kept - (p.subtotal - p.commission)
    for account, amount in payouts.items():
        out[account] -= amount
        out["payment_gateway"] += amount
    return {account: amount for account, amount in out.items() if amount != 0}


async def test_random_orders_reconcile(db_session: AsyncSession, provider: FakeProvider) -> None:
    rng = random.Random(SEED)  # noqa: S311 (a reproducible simulation, not security)
    users = make_user_factory(db_session)
    admin_user = await users(role=UserRole.ADMIN)
    admin = AdminActor(user=admin_user, ip=None)
    customers = [await users(role=UserRole.CUSTOMER) for _ in range(5)]
    merchants = []
    for i in range(3):
        owner = await users(role=UserRole.MERCHANT_OWNER)
        merchants.append((owner, await insert_merchant(db_session, owner, name=f"Shop {i}")))
    couriers = []
    for _ in range(3):
        courier_user = await users(role=UserRole.COURIER)
        couriers.append(
            (
                courier_user,
                await insert_courier(
                    db_session, courier_user, status=CourierStatus.APPROVED, with_documents=False
                ),
            )
        )

    now = datetime.now(UTC)
    simulated: list[Simulated] = []
    for _ in range(ORDER_COUNT):
        prices = random_prices(rng)
        fate = rng.choice(list(Fate))
        customer = rng.choice(customers)
        owner, merchant = rng.choice(merchants)
        courier_user, courier = rng.choice(couriers)
        order = await insert_priced_order(db_session, customer, merchant, prices, courier=courier)
        s = Simulated(order, prices, fate, customer, merchant.id, courier.id)
        simulated.append(s)

        if fate == Fate.PAID_AFTER_CUSTOMER_CANCEL:
            await orders_service.cancel_order(
                db_session, provider, customer, order.id, CancelIn(reason="Changed my mind"), now
            )
        await pay(
            db_session, provider, order.checkout_group_id, succeed=fate != Fate.PAYMENT_FAILED
        )

        match fate:
            case Fate.DELIVERED | Fate.DELIVERED_FULL_REFUND | Fate.DELIVERED_PARTIAL_REFUND:
                await deliver(db_session, owner, courier_user, order.id)
                if fate != Fate.DELIVERED:
                    payment = await payments_repository.payment_for_group(
                        db_session, order.checkout_group_id
                    )
                    assert payment is not None
                    s.refund = (
                        prices.total
                        if fate == Fate.DELIVERED_FULL_REFUND
                        else rng.randint(1, prices.total - 1)
                    )
                    await payments_service.request_refund(
                        db_session,
                        provider,
                        payment.id,
                        amount_santim=s.refund,
                        reason="Complaint upheld",
                        order_id=order.id,
                        now=now,
                    )
            case Fate.REJECTED:
                await orders_service.reject_order(
                    db_session,
                    provider,
                    owner,
                    order.id,
                    MerchantRejectIn(reason_code=RejectReasonCode.TOO_BUSY),
                    now,
                )
            case Fate.ADMIN_CANCEL_FULL | Fate.ADMIN_CANCEL_PARTIAL | Fate.ADMIN_CANCEL_NONE:
                choice = {
                    Fate.ADMIN_CANCEL_FULL: RefundChoice.FULL,
                    Fate.ADMIN_CANCEL_PARTIAL: RefundChoice.PARTIAL,
                    Fate.ADMIN_CANCEL_NONE: RefundChoice.NONE,
                }[fate]
                if choice == RefundChoice.PARTIAL:
                    s.refund = rng.randint(1, prices.total - 1)
                if choice != RefundChoice.FULL:
                    s.settlement = rng.choice(list(SettlementChoice))
                await orders_service.admin_cancel(
                    db_session,
                    provider,
                    admin,
                    order.id,
                    AdminCancelIn(
                        reason="Merchant closed early",
                        refund=choice,
                        amount_santim=s.refund if choice == RefundChoice.PARTIAL else None,
                        settlement=settlement_in(s.settlement),
                    ),
                    now,
                )
            case Fate.ADMIN_FAIL:
                s.settlement = rng.choice(list(SettlementChoice))
                await orders_service.admin_fail(
                    db_session,
                    admin,
                    order.id,
                    AdminFailIn(reason="Fraud suspected", settlement=settlement_in(s.settlement)),
                )
            case Fate.PAID_AFTER_CUSTOMER_CANCEL | Fate.PAYMENT_FAILED:
                pass

    # Pay out part of what each merchant and courier is owed.
    paid_out: dict[str, int] = {}
    for party_type, party_id in [
        *((PayoutPartyType.MERCHANT, m.id) for _, m in merchants),
        *((PayoutPartyType.COURIER, c.id) for _, c in couriers),
    ]:
        account = payouts_service.party_account(party_type, party_id)
        balance, _ = await payouts_service.available_santim(db_session, party_type, party_id)
        if balance <= 0:
            continue
        amount = rng.randint(1, balance)
        payout = await payouts_service.create_payout(
            db_session,
            admin,
            now,
            f"payout-{party_id}",
            PayoutCreateIn(
                party_type=party_type,
                party_id=party_id,
                amount_santim=amount,
                period_start=date(2026, 12, 1),
                period_end=date(2026, 12, 13),
            ),
        )
        await payouts_service.mark_paid(
            db_session,
            admin,
            payout.id,
            PayoutMarkPaidIn(method=PayoutMethod.TELEBIRR, reference=f"TB-{party_id.hex[:8]}"),
            now,
            f"mark-paid-{party_id}",
        )
        paid_out[account] = amount

    fates = {s.fate for s in simulated}
    assert len(fates) >= 6, fates  # the seed exercises most fates

    total = await db_session.scalar(select(func.sum(LedgerEntry.amount_santim)))
    assert total == 0
    unbalanced = (
        await db_session.execute(
            select(LedgerEntry.event_key)
            .group_by(LedgerEntry.event_key)
            .having(func.sum(LedgerEntry.amount_santim) != 0)
        )
    ).all()
    assert unbalanced == []
    assert await balances(db_session) == expected_balances(simulated, paid_out)
    # Every order is final, and none leaves its customer a balance.
    customer_left = {
        a: v for a, v in (await balances(db_session)).items() if a.startswith("customer:")
    }
    assert customer_left == {}
    settled = {s.fate for s in simulated if s.settlement is not None}
    assert settled & {Fate.ADMIN_CANCEL_PARTIAL, Fate.ADMIN_CANCEL_NONE, Fate.ADMIN_FAIL}
    for account in paid_out:
        assert (await balances(db_session)).get(account, 0) >= 0
    await check_balanced_now(db_session)


# ---------------------------------------------------------------------------
# Parcels: 30 random journeys through the payments and parcel flow services

PARCEL_COUNT = 30
PARCEL_SEED = 20261221
PARCEL_CANCELLATION_FEE = 2_500
PARCEL_RETURN_FEE_BPS = 3_000


class ParcelFate(StrEnum):
    PAYMENT_FAILED = "payment_failed"
    CANCELLED_UNPAID = "cancelled_unpaid"
    CANCELLED_SEARCHING = "cancelled_searching"  # full refund
    PAID_AFTER_CANCEL = "paid_after_cancel"  # refunded in full
    LATE_CANCEL = "late_cancel"  # refund minus the fee, which the courier keeps
    REFUSED = "refused"  # like a late cancel
    DELIVERED = "delivered"
    RETURNED = "returned"  # the courier earns as for a delivery
    FAILED_BEFORE_PICKUP = "failed_before_pickup"  # full refund
    FAILED_CARRIED = "failed_carried"  # full refund; the platform pays the courier
    # FX6 for parcels: a partial refund, the platform keeps the rest (the courier gets nothing).
    FAILED_PARTIAL_RETAIN = "failed_partial_retain"
    # No refund: the courier earns its share out of the price, the platform the rest.
    FAILED_NONE_COMPENSATE = "failed_none_compensate"
    # Delivered, then a goodwill refund the platform pays.
    DELIVERED_GOODWILL = "delivered_goodwill"


@dataclass
class SimulatedParcel:
    parcel_id: uuid.UUID
    total: int
    courier_earning: int
    fate: ParcelFate
    courier_id: uuid.UUID

    @property
    def partial_refund(self) -> int:
        return self.total // 3

    @property
    def goodwill(self) -> int:
        return self.total // 4


async def insert_priced_parcel(
    session: AsyncSession,
    sender: User,
    total: int,
    courier_earning: int,
    settings_version: int,
) -> ParcelOrder:
    """A parcel awaiting payment, priced as given (no quote)."""
    base = total // 2
    parcel = ParcelOrder(
        short_code=new_short_code(),
        sender_user_id=sender.id,
        size=ParcelSize.SMALL,
        pickup_location=point(*ADAMA),
        pickup_address_text="Kebele 04",
        pickup_contact_name="Abebe",
        pickup_contact_phone=sender.phone,
        dropoff_location=point(ADAMA[0] + 0.01, ADAMA[1]),
        dropoff_address_text="Bole area",
        dropoff_contact_name="Hana",
        dropoff_contact_phone="+251911000002",
        recipient_name="Hana",
        recipient_phone="+251911000002",
        description="Books",
        declared_value_santim=10_000,
        prohibited_items_confirmed_at=datetime.now(UTC),
        distance_m=1_400,
        base_fee_santim=base,
        distance_fee_santim=total - base,
        total_santim=total,
        courier_earning_santim=courier_earning,
        commission_santim=total - courier_earning,
        settings_version=settings_version,
    )
    session.add(parcel)
    await session.flush()
    return parcel


async def pay_parcel(
    session: AsyncSession, provider: FakeProvider, parcel: ParcelOrder, *, succeed: bool = True
) -> None:
    """Start the parcel's payment and apply the provider's verdict, as the webhook does."""
    payment_id = uuid.uuid4()
    payment = Payment(
        id=payment_id,
        parcel_id=parcel.id,
        provider=PaymentProviderName.FAKE,
        tx_ref=f"DP-{payment_id.hex}",
        amount_santim=parcel.total_santim,
        status=PaymentStatus.INITIATED,
    )
    session.add(payment)
    await session.flush()
    result = VerifyResult(
        status=VerifiedStatus.SUCCEEDED if succeed else VerifiedStatus.FAILED,
        amount_santim=parcel.total_santim,
        currency="ETB",
    )
    await payments_service.apply_verification(
        session, provider, payment_id, result, datetime.now(UTC)
    )


def expected_parcel_balances(parcels: list[SimulatedParcel]) -> dict[str, int]:
    """Who holds what, from the prices and fates alone (no ledger code involved)."""
    out: dict[str, int] = defaultdict(int)
    for s in parcels:
        courier = f"courier:{s.courier_id}"
        fee = min(PARCEL_CANCELLATION_FEE, s.total)
        match s.fate:
            case ParcelFate.LATE_CANCEL | ParcelFate.REFUSED:
                out["payment_gateway"] -= fee
                out[courier] += fee
            case ParcelFate.DELIVERED | ParcelFate.RETURNED:
                out["payment_gateway"] -= s.total
                out[courier] += s.courier_earning
                out["platform"] += s.total - s.courier_earning
            case ParcelFate.FAILED_CARRIED:
                out[courier] += s.courier_earning
                out["platform"] -= s.courier_earning
            case ParcelFate.FAILED_PARTIAL_RETAIN:
                out["payment_gateway"] -= s.total - s.partial_refund
                out["platform"] += s.total - s.partial_refund
            case ParcelFate.FAILED_NONE_COMPENSATE:
                out["payment_gateway"] -= s.total
                out[courier] += s.courier_earning
                out["platform"] += s.total - s.courier_earning
            case ParcelFate.DELIVERED_GOODWILL:
                out["payment_gateway"] -= s.total - s.goodwill
                out[courier] += s.courier_earning
                out["platform"] += s.total - s.courier_earning - s.goodwill
            case _:
                pass  # never paid, or paid and refunded in full
    return {account: amount for account, amount in out.items() if amount != 0}


async def test_random_parcel_journeys_reconcile(
    db_session: AsyncSession, provider: FakeProvider, storage: InMemoryStorage
) -> None:
    rng = random.Random(PARCEL_SEED)  # noqa: S311 (a reproducible simulation, not security)
    settings = await set_parcel_settings(
        db_session,
        enabled=True,
        cancellation_fee_santim=PARCEL_CANCELLATION_FEE,
        return_fee_bps=PARCEL_RETURN_FEE_BPS,
    )
    users = make_user_factory(db_session)
    admin = AdminActor(user=await users(role=UserRole.ADMIN), ip=None)
    senders = [await users(role=UserRole.CUSTOMER) for _ in range(4)]
    couriers = []
    for _ in range(3):
        courier_user = await users(role=UserRole.COURIER)
        courier = await insert_courier(
            db_session, courier_user, status=CourierStatus.APPROVED, with_documents=False
        )
        couriers.append((courier_user, courier))
    F = ParcelFate

    simulated: list[SimulatedParcel] = []
    for i in range(PARCEL_COUNT):
        # Every fate at least once, then random ones.
        fate = list(F)[i] if i < len(F) else rng.choice(list(F))
        total = rng.randint(1_000, 40_000)  # some below the cancellation fee
        earning = total * rng.randint(60, 90) // 100
        sender = rng.choice(senders)
        courier_user, courier = rng.choice(couriers)
        parcel = await insert_priced_parcel(db_session, sender, total, earning, settings.version)
        simulated.append(SimulatedParcel(parcel.id, total, earning, fate, courier.id))
        now = datetime.now(UTC)

        if fate == F.CANCELLED_UNPAID:
            await parcel_flow.cancel(db_session, provider, sender, parcel.id, ParcelCancelIn(), now)
            continue
        if fate == F.PAID_AFTER_CANCEL:
            await parcel_flow.cancel(db_session, provider, sender, parcel.id, ParcelCancelIn(), now)
        await pay_parcel(db_session, provider, parcel, succeed=fate != F.PAYMENT_FAILED)
        if fate in (F.PAYMENT_FAILED, F.PAID_AFTER_CANCEL):
            continue
        if fate == F.CANCELLED_SEARCHING:
            await parcel_flow.cancel(db_session, provider, sender, parcel.id, ParcelCancelIn(), now)
            continue
        if fate == F.FAILED_BEFORE_PICKUP:
            await parcel_flow.admin_fail(
                db_session,
                provider,
                storage,
                admin,
                parcel.id,
                AdminParcelFailIn(reason="Fraud"),
                now,
            )
            continue

        # A courier takes it, as an accepted offer does.
        locked = await parcels_repository.lock(db_session, parcel.id)
        assert locked is not None
        await PARCEL_JOBS.assign(db_session, locked, courier.id, Actor.system())
        await couriers_repository.adjust_order_count(db_session, courier.id, +1)
        await parcel_flow.arrived_at_pickup(db_session, courier_user, parcel.id, now)
        if fate == F.LATE_CANCEL:
            await parcel_flow.cancel(db_session, provider, sender, parcel.id, ParcelCancelIn(), now)
            continue
        if fate == F.REFUSED:
            reason = rng.choice(list(RefusalReason))
            await parcel_flow.refuse(
                db_session, provider, courier_user, parcel.id, RefuseIn(reason=reason), now
            )
            continue

        fresh = await parcels_repository.get(db_session, parcel.id)
        assert fresh is not None
        pickup_code = parcel_codes.current(fresh, CodeKind.PICKUP)
        assert pickup_code is not None
        key = await confirmed_upload(
            db_session, courier_user, purpose=UploadPurpose.PARCEL_COURIER_PHOTO
        )
        await parcel_flow.picked_up(
            db_session,
            courier_user,
            parcel.id,
            PickedUpIn(pickup_code=pickup_code, photo_key=key),
            now,
        )
        if fate in (F.FAILED_CARRIED, F.FAILED_PARTIAL_RETAIN, F.FAILED_NONE_COMPENSATE):
            body = {
                F.FAILED_CARRIED: AdminParcelFailIn(reason="Lost"),
                F.FAILED_PARTIAL_RETAIN: AdminParcelFailIn(
                    reason="Damaged",
                    refund=RefundChoice.PARTIAL,
                    amount_santim=simulated[-1].partial_refund,
                    settlement=ParcelSettlementIn(
                        choice=ParcelSettlementChoice.RETAIN_PLATFORM, reason="Fraud suspected"
                    ),
                ),
                F.FAILED_NONE_COMPENSATE: AdminParcelFailIn(
                    reason="Sender misdeclared",
                    refund=RefundChoice.NONE,
                    settlement=ParcelSettlementIn(
                        choice=ParcelSettlementChoice.COMPENSATE_COURIER, reason="Courier did it"
                    ),
                ),
            }[fate]
            await parcel_flow.admin_fail(db_session, provider, storage, admin, parcel.id, body, now)
            continue
        if fate == F.RETURNED:
            await parcel_flow.admin_return(
                db_session, storage, admin, parcel.id, AdminParcelReasonIn(reason="Refused"), now
            )
        await parcel_flow.arrived_at_dropoff(db_session, courier_user, parcel.id, now)
        fresh = await parcels_repository.get(db_session, parcel.id)
        assert fresh is not None
        await db_session.refresh(fresh)
        code = parcel_codes.current(fresh, CodeKind.DELIVERY)
        assert code is not None
        await parcel_flow.deliver(
            db_session, courier_user, parcel.id, ParcelDeliverIn(delivery_code=code), now
        )
        if fate == F.DELIVERED_GOODWILL:
            await parcel_flow.admin_refund(
                db_session,
                provider,
                storage,
                admin,
                parcel.id,
                AdminParcelRefundIn(amount_santim=simulated[-1].goodwill, reason="Late"),
                str(uuid.uuid4()),
                now,
            )

    assert {s.fate for s in simulated} == set(ParcelFate)
    # Every parcel ended (one unpaid parcel whose payment failed may still be retried).
    for s in simulated:
        ended = await parcels_repository.get(db_session, s.parcel_id)
        assert ended is not None
        await db_session.refresh(ended)
        assert ended.status in (ParcelStatus.PENDING_PAYMENT, *FINAL_PARCEL_STATUSES)
    ledger_total = await db_session.scalar(select(func.sum(LedgerEntry.amount_santim)))
    assert ledger_total == 0
    unbalanced = (
        await db_session.execute(
            select(LedgerEntry.event_key)
            .group_by(LedgerEntry.event_key)
            .having(func.sum(LedgerEntry.amount_santim) != 0)
        )
    ).all()
    assert unbalanced == []
    assert await balances(db_session) == expected_parcel_balances(simulated)
    # No sender is left holding a balance: every paid parcel was settled or refunded.
    assert not any(a.startswith("customer:") for a in await balances(db_session))
    for _, courier in couriers:
        await db_session.refresh(courier)
        assert courier.current_order_count == 0
    await check_balanced_now(db_session)
