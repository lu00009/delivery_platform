"""The same money paid out twice at the same moment: one wins, the balance holds.

Runs on real, committed connections (``live``), so the account lock really
blocks. Both calls reach the balance check together; each, once past the
lock, waits a moment before reading, so without the lock both would read the
same balance and both payouts would be accepted.
"""

import asyncio
import uuid
from datetime import UTC, date, datetime

import pytest
from redis.asyncio import Redis
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.dependencies import AdminActor
from app.modules.audit.models import AuditLog
from app.modules.ledger import repository as ledger_repository
from app.modules.ledger import service as ledger
from app.modules.ledger.models import LedgerEntry
from app.modules.payments.providers import FakeProvider
from app.modules.payouts import parties as payee
from app.modules.payouts import service as payouts_service
from app.modules.payouts import withdrawals
from app.modules.payouts.errors import PayoutExceedsBalance
from app.modules.payouts.models import (
    Payout,
    PayoutAccount,
    PayoutBatch,
    PayoutPartyType,
    PayoutStatus,
    PayoutStatusHistory,
)
from app.modules.payouts.providers import ManualProvider
from app.modules.payouts.schemas import CourierPayoutOut, PayoutCreateIn, PayoutOut, WithdrawIn
from app.modules.payouts.withdrawals import WeeklyReport
from tests.modules.ledger.cleanup import delete_ledger_entries
from tests.modules.ledger.helpers import Prices, deliver, insert_priced_order, pay
from tests.modules.orders.conftest import LiveData, live
from tests.modules.orders.helpers import Parties
from tests.modules.payouts.helpers import add_accounts

__all__ = ["live"]

PRICES = Prices(subtotal=30_000, commission=3_000)  # the merchant nets 27_000
HOLD_SECONDS = 0.3


async def test_two_payouts_for_the_same_money_one_wins(
    live: LiveData, redis: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    parties = await live.commit_parties()
    try:
        async with live.sessionmaker() as session:
            order = await insert_priced_order(
                session, parties.customer, parties.merchant, PRICES, courier=parties.courier
            )
            await pay(session, FakeProvider(redis, "http://test"), order.checkout_group_id)
            await deliver(session, parties.owner, parties.courier_user, order.id)
            await session.commit()

        arrived = asyncio.Barrier(2)
        real_lock = ledger_repository.lock_account

        async def lock_together(session: AsyncSession, account: str) -> None:
            await arrived.wait()
            await real_lock(session, account)
            await asyncio.sleep(HOLD_SECONDS)

        monkeypatch.setattr(ledger_repository, "lock_account", lock_together)
        admin = AdminActor(user=parties.admin, ip=None)

        async def request(key: str) -> PayoutOut:
            async with live.sessionmaker() as session:
                out = await payouts_service.create_payout(
                    session,
                    admin,
                    datetime.now(UTC),
                    key,
                    PayoutCreateIn(
                        party_type=PayoutPartyType.MERCHANT,
                        party_id=parties.merchant.id,
                        amount_santim=20_000,
                        period_start=date(2026, 12, 1),
                        period_end=date(2026, 12, 7),
                    ),
                )
                await session.commit()
                return out

        results = await asyncio.gather(
            request(uuid.uuid4().hex), request(uuid.uuid4().hex), return_exceptions=True
        )
        monkeypatch.undo()

        assert sorted(type(r).__name__ for r in results) == sorted(
            ["PayoutOut", PayoutExceedsBalance.__name__]
        ), results
        async with live.sessionmaker() as session:
            requested = list(
                await session.scalars(
                    select(Payout).where(
                        Payout.party_id == parties.merchant.id,
                        Payout.status == PayoutStatus.REQUESTED,
                    )
                )
            )
        assert [p.amount_santim for p in requested] == [20_000]
    finally:
        await delete_payouts(live, parties)


async def test_withdrawal_and_weekly_run_never_exceed_the_balance(
    live: LiveData, redis: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The courier taps Withdraw as the Monday run reaches them: the money is taken once."""
    parties = await live.commit_parties()
    try:
        async with live.sessionmaker() as session:
            await add_accounts(session, parties)
            parties.merchant.auto_weekly_payout = False
            await session.merge(parties.merchant)
            order = await insert_priced_order(
                session,
                parties.customer,
                parties.merchant,
                Prices(subtotal=30_000, commission=3_000, courier_earning=20_000),
                courier=parties.courier,
            )
            await pay(session, FakeProvider(redis, "http://test"), order.checkout_group_id)
            await deliver(session, parties.owner, parties.courier_user, order.id)
            await session.commit()

        arrived = asyncio.Barrier(2)
        real_lock = ledger_repository.lock_account

        async def lock_together(session: AsyncSession, account: str) -> None:
            await arrived.wait()
            await real_lock(session, account)
            await asyncio.sleep(HOLD_SECONDS)

        async def tap() -> CourierPayoutOut:
            async with live.sessionmaker() as session:
                party = await payee.of_courier(session, parties.courier_user)
                out = await withdrawals.withdraw(
                    session,
                    ManualProvider(),
                    parties.courier_user,
                    party,
                    WithdrawIn(amount_santim=15_000),
                    datetime.now(UTC),
                    uuid.uuid4().hex,
                    0,
                )
                await session.commit()
                return out

        monkeypatch.setattr(ledger_repository, "lock_account", lock_together)
        _, report = await asyncio.gather(
            tap(),
            withdrawals.run_weekly(live.sessionmaker, ManualProvider(), datetime.now(UTC), 0),
            return_exceptions=True,
        )
        monkeypatch.undo()

        assert isinstance(report, WeeklyReport) and report.errors == 0, report
        async with live.sessionmaker() as session:
            amounts = list(
                await session.scalars(
                    select(Payout.amount_santim).where(Payout.party_id == parties.courier.id)
                )
            )
            balance = await ledger.balance(session, ledger.courier_account(parties.courier.id))
        # Either order: 15_000 withdrawn (the rest is below the minimum), or all 20_000 weekly.
        assert amounts in ([15_000], [20_000])
        assert balance == 20_000 - sum(amounts)
    finally:
        await delete_payouts(live, parties)


async def delete_payouts(live: LiveData, parties: Parties) -> None:
    party_ids = [parties.merchant.id, parties.courier.id]
    payouts = select(Payout.id).where(Payout.party_id.in_(party_ids))
    async with live.sessionmaker() as session:
        await delete_ledger_entries(session, LedgerEntry.payout_id.in_(payouts))
        await session.execute(
            delete(PayoutStatusHistory).where(PayoutStatusHistory.payout_id.in_(payouts))
        )
        await session.execute(delete(Payout).where(Payout.party_id.in_(party_ids)))
        await session.execute(delete(PayoutBatch))
        await session.execute(delete(PayoutAccount).where(PayoutAccount.party_id.in_(party_ids)))
        await session.execute(delete(AuditLog).where(AuditLog.actor_user_id == parties.admin.id))
        await session.commit()
