"""Two couriers accept the same order at the same moment: exactly one gets it.

Runs on real, committed connections (``live``) and the app's real engine,
so the row locks really block. Both requests are held at the order lock
until both have arrived; whoever gets the row then waits for the other for
``MEET_TIMEOUT_SECONDS``. Without ``SELECT ... FOR UPDATE`` both would read
the order without a courier and both would assign themselves.
"""

import asyncio
import contextlib
import uuid
from collections.abc import AsyncIterator, Callable, Coroutine
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.storage import InMemoryStorage, get_storage
from app.main import create_app
from app.modules.couriers.models import Courier
from app.modules.dispatch.models import DeliveryOffer, OfferStatus
from app.modules.orders import repository as orders_repository
from app.modules.orders.models import Order
from app.modules.users.models import User
from tests.modules.dispatch.helpers import accepted_order, offer_url
from tests.modules.orders.conftest import LiveData

Headers = Callable[[User], dict[str, str]]
MEET_TIMEOUT_SECONDS = 0.5
ROUNDS = 5


@pytest.fixture
async def app(settings: Settings, storage: InMemoryStorage) -> AsyncIterator[FastAPI]:
    """The app on the real engine: no shared test connection, so row locks really block."""
    application = create_app(settings)
    application.dependency_overrides[get_storage] = lambda: storage
    yield application
    application.dependency_overrides.clear()


async def _all_at_once(
    monkeypatch: pytest.MonkeyPatch, *calls: Coroutine[Any, Any, Response]
) -> list[Response | BaseException]:
    start = asyncio.Barrier(len(calls))
    after_read = asyncio.Barrier(len(calls))
    lock_order = orders_repository.lock_order
    seen: set[asyncio.Task[Any] | None] = set()

    async def lock_then_meet(session: AsyncSession, order_id: uuid.UUID) -> Order | None:
        task = asyncio.current_task()
        if task in seen:  # a later lock of the same order in the same request
            return await lock_order(session, order_id)
        seen.add(task)
        await start.wait()
        order = await lock_order(session, order_id)
        with contextlib.suppress(TimeoutError, asyncio.BrokenBarrierError):
            await asyncio.wait_for(after_read.wait(), MEET_TIMEOUT_SECONDS)
        return order

    monkeypatch.setattr(orders_repository, "lock_order", lock_then_meet)
    try:
        return list(await asyncio.gather(*calls, return_exceptions=True))
    finally:
        monkeypatch.undo()


@pytest.mark.parametrize("round_", range(ROUNDS))
async def test_two_couriers_accepting_the_same_order_exactly_one_wins(
    live: LiveData,
    app: FastAPI,
    auth_headers: Headers,
    monkeypatch: pytest.MonkeyPatch,
    round_: int,
) -> None:
    parties = await live.commit_parties()
    rival = await live.commit_parties()  # only its courier is used
    couriers = [(parties.courier_user, parties.courier), (rival.courier_user, rival.courier)]
    expires_at = datetime.now(UTC) + timedelta(minutes=1)
    async with live.sessionmaker() as session:
        order = await accepted_order(session, parties)
        offer_ids = []
        for _, courier in couriers:
            row = await session.get_one(Courier, courier.id)
            row.is_online = True
            offer = DeliveryOffer(
                order_id=order.id,
                courier_id=courier.id,
                round=1,
                radius_m=5_000,
                distance_m=1_000,
                expires_at=expires_at,
            )
            session.add(offer)
            await session.flush()
            offer_ids.append(offer.id)
        await session.commit()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        results = await _all_at_once(
            monkeypatch,
            *(
                client.post(offer_url(offer_id, "accept"), headers=auth_headers(user))
                for (user, _), offer_id in zip(couriers, offer_ids, strict=True)
            ),
        )

    responses = [r for r in results if isinstance(r, Response)]
    assert len(responses) == 2, results
    codes = sorted(r.status_code for r in responses)
    assert codes == [200, 409], [r.text for r in responses]
    loser = next(r for r in responses if r.status_code == 409)
    assert loser.json()["error"]["code"] == "ALREADY_ASSIGNED"
    winner_index = next(i for i, r in enumerate(responses) if r.status_code == 200)
    winner = couriers[winner_index][1]
    loser_courier = couriers[1 - winner_index][1]

    async with live.sessionmaker() as session:
        final = await session.get_one(Order, order.id)
        offers = {
            o.courier_id: o.status
            for o in await session.scalars(
                select(DeliveryOffer).where(DeliveryOffer.order_id == order.id)
            )
        }
        counts = {
            c.id: c.current_order_count
            for c in await session.scalars(
                select(Courier).where(Courier.id.in_([winner.id, loser_courier.id]))
            )
        }

    assert final.courier_id == winner.id
    assert offers == {winner.id: OfferStatus.ACCEPTED, loser_courier.id: OfferStatus.OFFERED}
    assert counts == {winner.id: 1, loser_courier.id: 0}
