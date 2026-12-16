"""Reconciliation: 50 random orders through the real services, then the books must add up.

Each order gets random prices and one random fate. The money moves only
through the payments, orders and payouts services (never by writing ledger
rows here). Expected balances are computed independently, from the order's
prices and its fate alone, and must equal the ledger's; every event and the
whole ledger must sum to zero, and the database's own balance check must pass.
"""

import random
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import StrEnum

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.dependencies import AdminActor
from app.modules.couriers.models import CourierStatus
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
from app.modules.payments import repository as payments_repository
from app.modules.payments import service as payments_service
from app.modules.payments.providers import FakeProvider
from app.modules.payouts import service as payouts_service
from app.modules.payouts.models import PayoutMethod, PayoutPartyType
from app.modules.payouts.schemas import PayoutCreateIn, PayoutMarkPaidIn
from app.modules.users.models import User, UserRole
from tests.factories import make_user_factory
from tests.modules.catalog.helpers import insert_merchant
from tests.modules.couriers.helpers import insert_courier
from tests.modules.ledger.helpers import (
    Prices,
    balances,
    check_balanced_now,
    deliver,
    insert_priced_order,
    pay,
)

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
