"""What each business event writes to the ledger, and the database's guards on it."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.ledger import service as ledger
from app.modules.ledger.models import (
    GATEWAY_ACCOUNT,
    PLATFORM_ACCOUNT,
    LedgerEntry,
    LedgerEntryType,
)
from app.modules.orders import service as orders_service
from app.modules.orders.models import Order, OrderStatus, OrderStatusHistory
from app.modules.orders.schemas import CancelIn, MerchantRejectIn, RejectReasonCode
from app.modules.payments import repository as payments_repository
from app.modules.payments import service as payments_service
from app.modules.payments.providers import FakeProvider
from tests.modules.ledger.helpers import (
    Prices,
    balances,
    check_balanced_now,
    deliver,
    entries,
    insert_priced_order,
    pay,
)
from tests.modules.orders.helpers import Parties

PRICES = Prices(
    subtotal=40_000,
    delivery_fee=6_000,
    service_fee=1_000,
    discount=3_000,
    commission=4_000,
    courier_earning=4_500,
)  # total 44_000


def accounts(parties: Parties) -> tuple[str, str, str]:
    return (
        ledger.customer_account(parties.customer.id),
        ledger.merchant_account(parties.merchant.id),
        ledger.courier_account(parties.courier.id),
    )


async def delivered_order(
    session: AsyncSession, parties: Parties, provider: FakeProvider, prices: Prices = PRICES
) -> Order:
    order = await insert_priced_order(
        session, parties.customer, parties.merchant, prices, courier=parties.courier
    )
    await pay(session, provider, order.checkout_group_id)
    return await deliver(session, parties.owner, parties.courier_user, order.id)


# ---------------------------------------------------------------------------
# Capture and delivery


async def test_payment_success_captures_each_order(
    db_session: AsyncSession, parties: Parties, provider: FakeProvider
) -> None:
    order = await insert_priced_order(db_session, parties.customer, parties.merchant, PRICES)
    payment = await pay(db_session, provider, order.checkout_group_id)

    customer, _, _ = accounts(parties)
    assert await entries(db_session, ledger.capture_key(order.id)) == {
        (GATEWAY_ACCOUNT, "order_payment"): -44_000,
        (customer, "order_payment"): 44_000,
    }
    rows = await db_session.scalars(
        select(LedgerEntry).where(LedgerEntry.event_key == ledger.capture_key(order.id))
    )
    assert {(r.order_id, r.payment_id) for r in rows} == {(order.id, payment.id)}


async def test_failed_payment_writes_nothing(
    db_session: AsyncSession, parties: Parties, provider: FakeProvider
) -> None:
    order = await insert_priced_order(db_session, parties.customer, parties.merchant, PRICES)
    await pay(db_session, provider, order.checkout_group_id, succeed=False)

    assert await balances(db_session) == {}


async def test_delivery_shares_the_money(
    db_session: AsyncSession, parties: Parties, provider: FakeProvider
) -> None:
    order = await delivered_order(db_session, parties, provider)

    customer, merchant, courier = accounts(parties)
    assert await entries(db_session, ledger.delivery_key(order.id)) == {
        (customer, "order_payment"): -44_000,
        (merchant, "order_payment"): 40_000,
        (merchant, "commission"): -4_000,
        (PLATFORM_ACCOUNT, "commission"): 4_000,
        (courier, "courier_fee"): 4_500,
        (PLATFORM_ACCOUNT, "courier_fee"): -4_500,
        # delivery fee + service fee - discount
        (PLATFORM_ACCOUNT, "order_payment"): 4_000,
    }
    assert await balances(db_session) == {
        GATEWAY_ACCOUNT: -44_000,
        merchant: 40_000 - 4_000,
        courier: 4_500,
        # commission + delivery_fee - courier_earning + service_fee - discount
        PLATFORM_ACCOUNT: 4_000 + 6_000 - 4_500 + 1_000 - 3_000,
    }
    await check_balanced_now(db_session)


async def test_delivery_entries_share_the_transition_transaction(
    db_session: AsyncSession, parties: Parties, provider: FakeProvider
) -> None:
    """Postgres now() is the transaction start: both rows carry the same instant."""
    order = await delivered_order(db_session, parties, provider)

    delivered_at = await db_session.scalar(
        select(OrderStatusHistory.created_at).where(
            OrderStatusHistory.order_id == order.id,
            OrderStatusHistory.to_status == OrderStatus.DELIVERED,
        )
    )
    entry_times = set(
        await db_session.scalars(
            select(LedgerEntry.created_at).where(
                LedgerEntry.event_key == ledger.delivery_key(order.id)
            )
        )
    )
    assert entry_times == {delivered_at}


async def test_writing_an_event_twice_changes_nothing(
    db_session: AsyncSession, parties: Parties, provider: FakeProvider
) -> None:
    order = await delivered_order(db_session, parties, provider)
    before = await balances(db_session)

    assert await ledger.record_delivery(db_session, order) is False
    payment = await payments_repository.payment_for_group(db_session, order.checkout_group_id)
    assert payment is not None
    assert await ledger.record_capture(db_session, order, payment.id) is False
    assert await balances(db_session) == before


async def test_unbalanced_postings_are_refused_before_writing(db_session: AsyncSession) -> None:
    with pytest.raises(ledger.UnbalancedEvent):
        await ledger.post(
            db_session,
            "test:unbalanced",
            [ledger.Posting(PLATFORM_ACCOUNT, LedgerEntryType.ADJUSTMENT, 100)],
        )
    assert await balances(db_session) == {}


# ---------------------------------------------------------------------------
# Refunds


async def test_refund_of_a_rejected_order_returns_the_customer_money(
    db_session: AsyncSession, parties: Parties, provider: FakeProvider
) -> None:
    order = await insert_priced_order(db_session, parties.customer, parties.merchant, PRICES)
    await pay(db_session, provider, order.checkout_group_id)
    await orders_service.reject_order(
        db_session,
        provider,
        parties.owner,
        order.id,
        MerchantRejectIn(reason_code=RejectReasonCode.OUT_OF_STOCK),
        datetime.now(UTC),
    )

    customer, _, _ = accounts(parties)
    refund_rows = list(
        await db_session.scalars(
            select(LedgerEntry).where(LedgerEntry.entry_type == LedgerEntryType.REFUND)
        )
    )
    assert {(r.account, r.amount_santim) for r in refund_rows} == {
        (customer, -44_000),
        (GATEWAY_ACCOUNT, 44_000),
    }
    assert all(r.refund_id is not None and r.order_id == order.id for r in refund_rows)
    assert await balances(db_session) == {}


async def test_payment_after_cancellation_is_captured_and_refunded(
    db_session: AsyncSession, parties: Parties, provider: FakeProvider
) -> None:
    order = await insert_priced_order(db_session, parties.customer, parties.merchant, PRICES)
    await orders_service.cancel_order(
        db_session,
        provider,
        parties.customer,
        order.id,
        CancelIn(reason="Too slow"),
        datetime.now(UTC),
    )
    await pay(db_session, provider, order.checkout_group_id)

    customer, _, _ = accounts(parties)
    assert (await entries(db_session, ledger.capture_key(order.id)))[
        (customer, "order_payment")
    ] == 44_000
    assert await balances(db_session) == {}


async def test_full_refund_after_delivery_reverses_the_shares(
    db_session: AsyncSession, parties: Parties, provider: FakeProvider
) -> None:
    order = await delivered_order(db_session, parties, provider)
    payment = await payments_service.lock_payment_of_group(db_session, order.checkout_group_id)
    assert payment is not None
    refund = await payments_service.request_refund(
        db_session,
        provider,
        payment.id,
        amount_santim=44_000,
        reason="Food was cold",
        order_id=order.id,
        now=datetime.now(UTC),
    )

    _, merchant, courier = accounts(parties)
    assert await entries(db_session, ledger.refund_key(refund.id)) == {
        (merchant, "refund"): -36_000,
        (courier, "refund"): -4_500,
        (PLATFORM_ACCOUNT, "refund"): -3_500,
        (GATEWAY_ACCOUNT, "refund"): 44_000,
    }
    assert await balances(db_session) == {}
    await check_balanced_now(db_session)


async def test_partial_refund_after_delivery_is_funded_by_the_platform(
    db_session: AsyncSession, parties: Parties, provider: FakeProvider
) -> None:
    order = await delivered_order(db_session, parties, provider)
    payment = await payments_service.lock_payment_of_group(db_session, order.checkout_group_id)
    assert payment is not None
    await payments_service.request_refund(
        db_session,
        provider,
        payment.id,
        amount_santim=1_000,
        reason="Missing drink",
        order_id=order.id,
        now=datetime.now(UTC),
    )

    _, merchant, courier = accounts(parties)
    assert await balances(db_session) == {
        GATEWAY_ACCOUNT: -44_000 + 1_000,
        merchant: 36_000,
        courier: 4_500,
        PLATFORM_ACCOUNT: 3_500 - 1_000,
    }


# ---------------------------------------------------------------------------
# Database guards


async def _one_entry(session: AsyncSession) -> LedgerEntry:
    await ledger.post(
        session,
        "test:pair",
        [
            ledger.Posting(PLATFORM_ACCOUNT, LedgerEntryType.ADJUSTMENT, 100),
            ledger.Posting(GATEWAY_ACCOUNT, LedgerEntryType.ADJUSTMENT, -100),
        ],
    )
    # Fire the deferred balance check now: TRUNCATE refuses a table with pending trigger events.
    await check_balanced_now(session)
    entry = await session.scalar(select(LedgerEntry).where(LedgerEntry.event_key == "test:pair"))
    assert entry is not None
    return entry


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE ledger_entries SET amount_santim = 1 WHERE event_key = 'test:pair'",
        "DELETE FROM ledger_entries WHERE event_key = 'test:pair'",
        "TRUNCATE ledger_entries",
    ],
    ids=["update", "delete", "truncate"],
)
async def test_entries_cannot_be_changed_or_removed(
    db_session: AsyncSession, statement: str
) -> None:
    await _one_entry(db_session)

    with pytest.raises(DBAPIError, match="append-only"):
        async with db_session.begin_nested():
            await db_session.execute(text(statement))
    assert await db_session.scalar(select(func.count()).select_from(LedgerEntry)) == 2


async def test_database_refuses_an_unbalanced_event(db_session: AsyncSession) -> None:
    with pytest.raises(IntegrityError, match="does not balance"):
        async with db_session.begin_nested():
            db_session.add(
                LedgerEntry(
                    event_key="test:lopsided",
                    account=PLATFORM_ACCOUNT,
                    entry_type=LedgerEntryType.ADJUSTMENT,
                    amount_santim=100,
                )
            )
            await db_session.flush()
            await check_balanced_now(db_session)


async def test_database_refuses_a_malformed_account(db_session: AsyncSession) -> None:
    with pytest.raises(IntegrityError, match="account_format"):
        async with db_session.begin_nested():
            db_session.add(
                LedgerEntry(
                    event_key="test:bad",
                    account="merchant:not-a-uuid",
                    entry_type=LedgerEntryType.ADJUSTMENT,
                    amount_santim=100,
                )
            )
            await db_session.flush()
