"""A merchant accepting and the customer cancelling at the same moment: exactly one wins.

Runs on real, committed connections (``live``): the cancel goes through
``POST /orders/{id}/cancel`` on the app's real engine, the accept through
``state_machine.transition`` in its own session, as the merchant endpoint will.
"""

import asyncio
import contextlib
import uuid
from collections.abc import AsyncIterator, Callable, Coroutine
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.storage import InMemoryStorage, get_storage
from app.main import create_app
from app.modules.orders import repository, state_machine
from app.modules.orders.errors import InvalidTransition
from app.modules.orders.models import ActorRole, Order, OrderStatus
from app.modules.users.models import User
from tests.modules.orders.conftest import LiveData
from tests.modules.orders.helpers import advance, history_rows, insert_order, order_url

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
    """Run the calls so that, without the row lock, both would read ``payment_confirmed``.

    Both start the lock query together. Whoever gets the row then waits for
    the other to have read it too, for at most ``MEET_TIMEOUT_SECONDS``. With
    ``FOR UPDATE`` the other is blocked until the first commits, so the first
    waits out the timeout alone and the second then reads the new status.
    """
    start = asyncio.Barrier(len(calls))
    after_read = asyncio.Barrier(len(calls))
    lock_order = repository.lock_order
    # Only each call's first lock meets: the cancel locks the order twice in
    # one transaction (the payments lock order, then the transition).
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
async def test_accept_and_cancel_at_once_exactly_one_wins(
    live: LiveData,
    app: FastAPI,
    auth_headers: Headers,
    monkeypatch: pytest.MonkeyPatch,
    round_: int,
) -> None:
    parties = await live.commit_parties()
    async with live.sessionmaker() as session:
        order = await insert_order(session, parties.customer, parties.merchant)
        await advance(session, parties, order.id, S.PAYMENT_CONFIRMED)
        await session.commit()

    async def merchant_accepts() -> Order:
        async with live.sessionmaker() as session:
            accepted = await state_machine.transition(
                session, order.id, S.ACCEPTED, parties.actor(ActorRole.MERCHANT)
            )
            await session.commit()
            return accepted

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        accept_result, cancel_result = await _all_at_once(
            monkeypatch,
            merchant_accepts(),
            client.post(
                order_url(order.id, "cancel"),
                json={"reason": "Taking too long"},
                headers=auth_headers(parties.customer),
            ),
        )

    assert isinstance(cancel_result, Response)
    accepted = isinstance(accept_result, Order)
    cancelled = cancel_result.status_code == 200
    assert accepted != cancelled, (accept_result, cancel_result.text)

    if accepted:
        assert cancel_result.status_code == 409
        assert cancel_result.json()["error"]["code"] == "INVALID_TRANSITION"
        assert cancel_result.json()["error"]["details"]["current_status"] == "accepted"
    else:
        assert isinstance(accept_result, InvalidTransition), accept_result
        assert accept_result.details["current_status"] == "cancelled"

    winner = S.ACCEPTED if accepted else S.CANCELLED
    async with live.sessionmaker() as session:
        final = await session.get_one(Order, order.id)
        assert final.status == winner
        assert final.version == 3  # created, payment_confirmed, one winner
        moves = [(h.from_status, h.to_status) for h in await history_rows(session, order.id)]
    assert moves == [
        (None, S.PENDING_PAYMENT),
        (S.PENDING_PAYMENT, S.PAYMENT_CONFIRMED),
        (S.PAYMENT_CONFIRMED, winner),
    ]
