"""The accept timeout and the merchant's accept at the same moment: exactly one wins.

Runs on real, committed connections (``live``): the accept goes through
``POST /merchant/orders/{id}/accept`` on the app's real engine, the timeout
through ``service.expire_unaccepted`` (what the Celery task runs) with its own
session. Without the re-check under the lock, the timeout would read
``payment_confirmed``, wait, and reject (and refund) an order the merchant had
just accepted.
"""

import asyncio
import contextlib
import uuid
from collections.abc import AsyncIterator, Callable, Coroutine
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.storage import InMemoryStorage, get_storage
from app.main import create_app
from app.modules.orders import repository, service
from app.modules.orders.models import Order, OrderStatus
from app.modules.payments import service as payments_service
from app.modules.payments.models import Refund
from app.modules.payments.providers import FakeProvider
from app.modules.users.models import User
from tests.modules.orders.conftest import LiveData
from tests.modules.orders.helpers import (
    confirm_paid,
    history_rows,
    insert_order,
    insert_succeeded_payment,
    merchant_order_url,
)

S = OrderStatus
Headers = Callable[[User], dict[str, str]]
MEET_TIMEOUT_SECONDS = 0.5
# Repeated: which side wins varies, and each run must still have exactly one winner.
ROUNDS = 5


@pytest.fixture
async def app(settings: Settings, storage: InMemoryStorage) -> AsyncIterator[FastAPI]:
    """The app on the real engine: no shared test connection, so row locks really block."""
    application = create_app(settings)
    application.dependency_overrides[get_storage] = lambda: storage
    yield application
    application.dependency_overrides.clear()


async def _all_at_once(
    monkeypatch: pytest.MonkeyPatch, *calls: Coroutine[Any, Any, object]
) -> list[object]:
    """Run the calls so that, without the row lock, each would read ``payment_confirmed``.

    Each call's first order lock waits for the others to get there too; whoever
    gets the row then waits for the others to have read it, for at most
    ``MEET_TIMEOUT_SECONDS``. With ``FOR UPDATE`` the others are blocked until
    the first commits, so it waits out the timeout alone and they then read the
    new status. Later locks of the same order in the same call (the state
    machine locking it again) pass straight through.
    """
    start = asyncio.Barrier(len(calls))
    after_read = asyncio.Barrier(len(calls))
    lock_order = repository.lock_order
    seen: set[asyncio.Task[Any] | None] = set()

    async def lock_then_meet(session: AsyncSession, order_id: uuid.UUID) -> Order | None:
        task = asyncio.current_task()
        first = task not in seen
        seen.add(task)
        if not first:
            return await lock_order(session, order_id)
        await start.wait()
        order = await lock_order(session, order_id)
        with contextlib.suppress(TimeoutError, asyncio.BrokenBarrierError):
            await asyncio.wait_for(after_read.wait(), MEET_TIMEOUT_SECONDS)
        return order

    monkeypatch.setattr(repository, "lock_order", lock_then_meet)
    try:
        return list(await asyncio.gather(*calls, return_exceptions=True))
    finally:
        monkeypatch.undo()


@pytest.mark.parametrize("round_", range(ROUNDS))
async def test_timeout_and_accept_at_once_exactly_one_wins(
    live: LiveData,
    app: FastAPI,
    redis: Redis,
    auth_headers: Headers,
    monkeypatch: pytest.MonkeyPatch,
    round_: int,
) -> None:
    parties = await live.commit_parties()
    async with live.sessionmaker() as session:
        order = await insert_order(session, parties.customer, parties.merchant)
        await insert_succeeded_payment(session, order.checkout_group_id)
        await confirm_paid(session, [order.id])
        await session.commit()
    provider = FakeProvider(redis, "http://api.test")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        timeout_result, accept_result = await _all_at_once(
            monkeypatch,
            service.expire_unaccepted(live.sessionmaker, provider, order.id, datetime.now(UTC)),
            client.post(
                merchant_order_url(order.id, "accept"),
                json={"prep_minutes": 15},
                headers=auth_headers(parties.owner),
            ),
        )

    assert isinstance(accept_result, Response), accept_result
    assert isinstance(timeout_result, bool), timeout_result
    accepted = accept_result.status_code == 200
    assert accepted != timeout_result, (timeout_result, accept_result.text)

    async with live.sessionmaker() as session:
        final = await session.get_one(Order, order.id)
        moves = [(h.from_status, h.to_status) for h in await history_rows(session, order.id)]
        refunds = list(await session.scalars(select(Refund).where(Refund.order_id == order.id)))

    winner = S.ACCEPTED if accepted else S.REJECTED
    assert final.status == winner
    assert moves == [
        (None, S.PENDING_PAYMENT),
        (S.PENDING_PAYMENT, S.PAYMENT_CONFIRMED),
        (S.PAYMENT_CONFIRMED, winner),
    ]
    if accepted:
        assert refunds == []
    else:
        assert accept_result.status_code == 409
        assert accept_result.json()["error"]["code"] == "INVALID_TRANSITION"
        assert accept_result.json()["error"]["details"]["current_status"] == "rejected"
        assert final.cancel_reason == "MERCHANT_TIMEOUT"
        assert [r.amount_santim for r in refunds] == [order.total_santim]


ACCEPT_WAIT_SECONDS = 5.0


async def test_accept_never_waits_for_the_checkout_group_lock(
    live: LiveData, app: FastAPI, auth_headers: Headers
) -> None:
    """Accept writes the order once, so it takes no lock on the checkout group.

    The timeout and payments lock the group, then the payment, then the order.
    A second UPDATE of the order in the accept transaction would make Postgres
    re-check the order's foreign keys (``FOR KEY SHARE`` on the group) and
    wait behind them: a deadlock when they are waiting for the order.
    """
    parties = await live.commit_parties()
    async with live.sessionmaker() as session:
        order = await insert_order(session, parties.customer, parties.merchant)
        await insert_succeeded_payment(session, order.checkout_group_id)
        await confirm_paid(session, [order.id])
        await session.commit()

    async with (
        live.sessionmaker() as holder,
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        assert await payments_service.lock_payment_of_group(holder, order.checkout_group_id)
        response = await asyncio.wait_for(
            client.post(
                merchant_order_url(order.id, "accept"),
                json={"prep_minutes": 15},
                headers=auth_headers(parties.owner),
            ),
            ACCEPT_WAIT_SECONDS,
        )
        await holder.rollback()

    assert response.status_code == 200, response.text
    assert response.json()["prep_minutes"] == 15
