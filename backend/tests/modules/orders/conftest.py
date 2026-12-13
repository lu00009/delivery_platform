"""The ``live`` fixture: committed rows on the app's real engine, deleted after the test.

The usual fixtures run every session of a test on one connection (with
savepoints), where row locks cannot block and the Celery task's own engine
cannot see the data. Tests that need either use ``live`` instead of
``db_session``.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field

import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.session import get_sessionmaker
from app.modules.couriers.models import Courier
from app.modules.deliveries.models import DeliveryIssue
from app.modules.dispatch.models import DeliveryOffer, DispatchJob
from app.modules.ledger.models import LedgerEntry
from app.modules.merchants.models import Merchant
from app.modules.orders.models import (
    CheckoutGroup,
    Order,
    OrderEvent,
    OrderItem,
    OrderStatusHistory,
)
from app.modules.payments.models import Payment, Refund
from app.modules.users.models import User
from tests.modules.ledger.cleanup import delete_ledger_entries
from tests.modules.orders.helpers import Parties, insert_parties


@dataclass
class LiveData:
    sessionmaker: async_sessionmaker[AsyncSession]
    parties: list[Parties] = field(default_factory=list)

    async def commit_parties(self) -> Parties:
        async with self.sessionmaker() as session:
            parties = await insert_parties(session)
            await session.commit()
        self.parties.append(parties)
        return parties

    async def delete_committed(self) -> None:
        user_ids = [uid for p in self.parties for uid in p.user_ids]
        merchant_ids = [p.merchant.id for p in self.parties]
        async with self.sessionmaker() as session:
            orders = select(Order.id).where(Order.customer_id.in_(user_ids))
            groups = select(CheckoutGroup.id).where(CheckoutGroup.customer_id.in_(user_ids))
            payments = select(Payment.id).where(Payment.checkout_group_id.in_(groups))
            await delete_ledger_entries(
                session, LedgerEntry.order_id.in_(orders) | LedgerEntry.payment_id.in_(payments)
            )
            await session.execute(delete(Refund).where(Refund.payment_id.in_(payments)))
            await session.execute(delete(Payment).where(Payment.checkout_group_id.in_(groups)))
            for table in (
                DispatchJob,
                DeliveryOffer,
                DeliveryIssue,
                OrderEvent,
                OrderStatusHistory,
                OrderItem,
            ):
                await session.execute(delete(table).where(table.order_id.in_(orders)))
            await session.execute(delete(Order).where(Order.customer_id.in_(user_ids)))
            await session.execute(
                delete(CheckoutGroup).where(CheckoutGroup.customer_id.in_(user_ids))
            )
            await session.execute(delete(Courier).where(Courier.user_id.in_(user_ids)))
            # A merchant takes its staff along.
            await session.execute(delete(Merchant).where(Merchant.id.in_(merchant_ids)))
            await session.execute(delete(User).where(User.id.in_(user_ids)))
            await session.commit()


@pytest.fixture
async def live(test_database: None) -> AsyncIterator[LiveData]:
    data = LiveData(sessionmaker=get_sessionmaker())
    try:
        yield data
    finally:
        await data.delete_committed()
