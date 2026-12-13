"""The ``order_events`` relay: publish in order, mark processed only after a publish succeeded."""

import asyncio
import json
import threading
import uuid
from collections.abc import AsyncIterator

import pytest
from redis.asyncio import Redis
from redis.asyncio.client import PubSub
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.session import get_engine
from app.modules.orders import outbox, repository, tasks
from app.modules.orders.models import Order, OrderEvent, OrderStatus
from app.modules.orders.outbox import ORDER_EVENTS_CHANNEL, BatchResult, relay_all, relay_batch
from app.modules.orders.outbox import request_relay as real_request_relay
from app.worker import celery_app
from tests.modules.orders.conftest import LiveData
from tests.modules.orders.helpers import Parties, advance, insert_order, insert_parties

S = OrderStatus
PUBLISH_WAIT_SECONDS = 2.0


class FakePublisher:
    """Records what it publishes; raises on the calls listed in ``fail_on`` (1-based)."""

    def __init__(self, fail_on: frozenset[int] = frozenset()) -> None:
        self.messages: list[tuple[str, dict[str, object]]] = []
        self.calls = 0
        self.fail_on = fail_on

    async def publish(self, channel: str, message: str) -> None:
        self.calls += 1
        if self.calls in self.fail_on:
            raise ConnectionError("redis is down")
        self.messages.append((channel, json.loads(message)))

    @property
    def to_statuses(self) -> list[object]:
        return [payload["to_status"] for _, payload in self.messages]


@pytest.fixture
async def parties(db_session: AsyncSession) -> Parties:
    return await insert_parties(db_session)


@pytest.fixture
async def order(db_session: AsyncSession, parties: Parties) -> Order:
    """An order with three unprocessed events: created, payment_confirmed, accepted."""
    order = await insert_order(db_session, parties.customer, parties.merchant)
    await advance(db_session, parties, order.id, S.ACCEPTED)
    return order


async def _unprocessed(session: AsyncSession, order_id: uuid.UUID) -> list[OrderEvent]:
    result = await session.scalars(
        select(OrderEvent)
        .where(OrderEvent.order_id == order_id, OrderEvent.processed_at.is_(None))
        .order_by(OrderEvent.id)
        .execution_options(populate_existing=True)
    )
    return list(result)


async def test_relay_publishes_oldest_first_and_marks_processed(
    db_session: AsyncSession, order: Order
) -> None:
    publisher = FakePublisher()

    result = await relay_batch(db_session, publisher)

    assert result == BatchResult(published=3, more=False)
    assert {channel for channel, _ in publisher.messages} == {ORDER_EVENTS_CHANNEL}
    assert publisher.to_statuses == ["pending_payment", "payment_confirmed", "accepted"]
    assert publisher.messages[0][1]["event_type"] == "order.created"
    assert await _unprocessed(db_session, order.id) == []

    again = FakePublisher()
    assert await relay_batch(db_session, again) == BatchResult(published=0, more=False)
    assert again.messages == []


async def test_failed_publish_leaves_that_event_and_later_ones(
    db_session: AsyncSession, order: Order
) -> None:
    failing = FakePublisher(fail_on=frozenset({2}))

    result = await relay_batch(db_session, failing)

    assert result == BatchResult(published=1, more=False)
    assert failing.to_statuses == ["pending_payment"]
    left = await _unprocessed(db_session, order.id)
    assert [e.payload["to_status"] for e in left] == ["payment_confirmed", "accepted"]

    # The next run starts where this one stopped, in order.
    healthy = FakePublisher()
    await relay_batch(db_session, healthy)
    assert healthy.to_statuses == ["payment_confirmed", "accepted"]
    assert await _unprocessed(db_session, order.id) == []


async def test_relay_does_nothing_while_another_relay_runs(
    db_session: AsyncSession, order: Order
) -> None:
    async with get_engine().connect() as other:
        await other.begin()
        await other.execute(
            text("SELECT pg_advisory_xact_lock(:key)"),
            {"key": repository.RELAY_ADVISORY_LOCK_KEY},
        )
        publisher = FakePublisher()

        assert await relay_batch(db_session, publisher) == BatchResult(published=0, more=False)

        assert publisher.messages == []
        assert len(await _unprocessed(db_session, order.id)) == 3
        await other.rollback()


async def test_relay_all_works_through_every_batch(
    db_sessionmaker: async_sessionmaker[AsyncSession],
    db_session: AsyncSession,
    order: Order,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(outbox, "BATCH_SIZE", 2)
    publisher = FakePublisher()

    assert await relay_all(db_sessionmaker, publisher) == 3

    assert publisher.to_statuses == ["pending_payment", "payment_confirmed", "accepted"]
    assert await _unprocessed(db_session, order.id) == []


async def test_relay_all_stops_at_a_failure(
    db_sessionmaker: async_sessionmaker[AsyncSession],
    db_session: AsyncSession,
    order: Order,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(outbox, "BATCH_SIZE", 2)

    assert await relay_all(db_sessionmaker, FakePublisher(fail_on=frozenset({3}))) == 2

    left = await _unprocessed(db_session, order.id)
    assert [e.payload["to_status"] for e in left] == ["accepted"]


# ---------------------------------------------------------------------------
# Redis, the Celery task and the after-commit request


@pytest.fixture
async def subscriber(redis: Redis) -> AsyncIterator[PubSub]:
    pubsub = redis.pubsub()
    await pubsub.subscribe(ORDER_EVENTS_CHANNEL)
    await pubsub.get_message(timeout=PUBLISH_WAIT_SECONDS)  # the subscribe confirmation
    yield pubsub
    await pubsub.aclose()


async def test_redis_publisher_reaches_subscribers(redis: Redis, subscriber: PubSub) -> None:
    await outbox.RedisEventPublisher(redis).publish(ORDER_EVENTS_CHANNEL, '{"x": 1}')
    message = await subscriber.get_message(
        ignore_subscribe_messages=True, timeout=PUBLISH_WAIT_SECONDS
    )
    assert message is not None
    assert message["data"] == b'{"x": 1}'


async def test_task_publishes_committed_events_to_redis(live: LiveData, subscriber: PubSub) -> None:
    parties = await live.commit_parties()
    async with live.sessionmaker() as session:
        order = await insert_order(session, parties.customer, parties.merchant)
        await advance(session, parties, order.id, S.PAYMENT_CONFIRMED)
        await session.commit()

    assert await tasks._relay() >= 2

    received = []
    while message := await subscriber.get_message(
        ignore_subscribe_messages=True, timeout=PUBLISH_WAIT_SECONDS
    ):
        payload = json.loads(message["data"])
        if payload["order_id"] == str(order.id):
            received.append(payload["to_status"])
    assert received == ["pending_payment", "payment_confirmed"]
    async with live.sessionmaker() as session:
        assert await _unprocessed(session, order.id) == []


def test_beat_runs_the_relay_every_two_seconds() -> None:
    entry = celery_app.conf.beat_schedule["relay-order-events"]
    assert entry["task"] == tasks.RELAY_TASK_NAME
    assert entry["schedule"] == outbox.RELAY_INTERVAL_SECONDS == 2.0
    assert tasks.RELAY_TASK_NAME in celery_app.tasks
    assert "app.modules.orders.tasks" in celery_app.conf.include


async def test_request_relay_queues_the_task_off_the_event_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    queued = threading.Event()
    threads: list[threading.Thread] = []

    def enqueue() -> None:
        threads.append(threading.current_thread())
        queued.set()

    monkeypatch.setattr(outbox, "_enqueue_relay", enqueue)

    real_request_relay()

    assert await asyncio.to_thread(queued.wait, PUBLISH_WAIT_SECONDS)
    assert threads[0] is not threading.main_thread()


def test_enqueue_failure_is_only_logged(monkeypatch: pytest.MonkeyPatch) -> None:
    def broker_down(**_: object) -> None:
        raise ConnectionError("broker is down")

    monkeypatch.setattr(tasks.relay_order_events, "apply_async", broker_down)
    outbox._enqueue_relay()  # does not raise


def test_enqueue_sends_without_retrying(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, object]] = []
    monkeypatch.setattr(
        tasks.relay_order_events, "apply_async", lambda **kwargs: calls.append(kwargs)
    )
    outbox._enqueue_relay()
    assert calls == [{"retry": False}]
