"""Two admins paying out the same money at the same moment: one wins, the balance holds.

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
from app.modules.payments.providers import FakeProvider
from app.modules.payouts import service as payouts_service
from app.modules.payouts.errors import PayoutExceedsBalance
from app.modules.payouts.models import Payout, PayoutPartyType, PayoutStatus
from app.modules.payouts.schemas import PayoutCreateIn, PayoutOut
from tests.modules.ledger.helpers import Prices, deliver, insert_priced_order, pay
from tests.modules.orders.conftest import LiveData, live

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
        async with live.sessionmaker() as session:
            await session.execute(delete(Payout).where(Payout.party_id == parties.merchant.id))
            await session.execute(
                delete(AuditLog).where(AuditLog.actor_user_id == parties.admin.id)
            )
            await session.commit()
