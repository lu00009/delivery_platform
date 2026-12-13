"""The relay queues one push task per notifying event; the Celery task sends it."""

from typing import Any

import pytest
from redis.asyncio import Redis
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.notifications import enqueue, tasks
from app.modules.notifications.enqueue import SEND_FOR_EVENT_TASK, enqueue_for_event
from app.modules.notifications.models import Notification
from app.modules.orders import event_types
from app.modules.orders.models import OrderEvent, OrderStatus
from app.modules.orders.outbox import BatchResult, RedisEventPublisher, relay_batch
from app.worker import TASK_MODULES, celery_app
from tests.modules.notifications.helpers import last_payload
from tests.modules.orders.conftest import LiveData
from tests.modules.orders.helpers import Parties, advance, confirm_paid, insert_order

S = OrderStatus


async def test_relay_queues_only_events_that_notify(
    db_session: AsyncSession,
    redis: Redis,
    parties: Parties,
    push_tasks: list[dict[str, Any]],
) -> None:
    order = await insert_order(db_session, parties.customer, parties.merchant)
    await advance(db_session, parties, order.id, S.PREPARING)  # created, paid, accepted, preparing

    result = await relay_batch(
        db_session, RedisEventPublisher(redis), after_publish=enqueue_for_event
    )

    assert result.published == 4
    assert [p["to_status"] for p in push_tasks] == ["payment_confirmed", "accepted"]


async def test_event_stays_unprocessed_when_the_task_cannot_be_queued(
    db_session: AsyncSession,
    redis: Redis,
    parties: Parties,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broker_down(_: dict[str, Any]) -> None:
        raise ConnectionError("broker is down")

    monkeypatch.setattr(enqueue, "_send", broker_down)
    order = await insert_order(db_session, parties.customer, parties.merchant)
    await confirm_paid(db_session, [order.id])

    result = await relay_batch(
        db_session, RedisEventPublisher(redis), after_publish=enqueue_for_event
    )

    # order.created notifies nobody and goes through; payment_confirmed waits for the next run.
    assert result == BatchResult(published=1, more=False)
    unprocessed = await db_session.scalars(
        select(OrderEvent.event_type).where(
            OrderEvent.order_id == order.id, OrderEvent.processed_at.is_(None)
        )
    )
    assert list(unprocessed) == [event_types.STATUS_CHANGED]


def test_task_is_registered() -> None:
    assert "app.modules.notifications.tasks" in TASK_MODULES
    assert SEND_FOR_EVENT_TASK in celery_app.tasks


async def test_task_records_and_pushes_with_its_own_engine(live: LiveData) -> None:
    parties = await live.commit_parties()
    async with live.sessionmaker() as session:
        order = await insert_order(session, parties.customer, parties.merchant)
        await confirm_paid(session, [order.id])
        payload = await last_payload(session, order.id, event_types.STATUS_CHANGED)
        await session.commit()
    try:
        # The fake adapter (PUSH_PROVIDER=fake in tests): customer and merchant owner.
        assert await tasks._send_for_event(payload) == 2
        assert await tasks._send_for_event(payload) == 0
    finally:
        async with live.sessionmaker() as session:
            await session.execute(delete(Notification).where(Notification.order_id == order.id))
            await session.commit()
