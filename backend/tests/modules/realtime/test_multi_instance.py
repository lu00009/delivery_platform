"""Two app instances (two hubs, two Redis subscriptions) behave as one service."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from fastapi import FastAPI
from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.orders.models import OrderStatus
from app.modules.realtime import service
from app.modules.users.models import User
from tests.modules.catalog.helpers import API
from tests.modules.orders.helpers import Parties, advance, confirm_paid, insert_order
from tests.modules.realtime.conftest import Connect, relay
from tests.modules.realtime.wsclient import AsgiWebSocket

S = OrderStatus
LOCATION_URL = f"{API}/courier/location"


async def _drain(ws: AsgiWebSocket) -> None:
    """Read everything already sent, until the socket goes quiet."""
    try:
        while True:
            await ws.receive_event(0.3)
    except TimeoutError:
        return


async def test_one_publish_reaches_connections_on_every_instance(
    app: FastAPI,
    second_app: FastAPI,
    db_session: AsyncSession,
    redis: Redis,
    parties: Parties,
    other: Parties,
    connect: Connect,
) -> None:
    async with (
        connect(parties.customer) as phone,
        connect(parties.customer, on=second_app) as laptop,
        connect(parties.owner, on=second_app) as merchant,
        connect(other.customer, on=second_app) as stranger,
    ):
        assert app.state.realtime_hub.connection_count == 1
        assert second_app.state.realtime_hub.connection_count == 3

        order = await insert_order(db_session, parties.customer, parties.merchant)
        await confirm_paid(db_session, [order.id])
        assert await relay(db_session, redis) == 2  # published once

        on_phone = await phone.events(2)
        on_laptop = await laptop.events(2)
        on_merchant = await merchant.receive_event()
        await stranger.assert_silent()
        await phone.assert_silent()  # once per instance, not once per subscriber

    assert [e["event_id"] for e in on_phone] == [e["event_id"] for e in on_laptop]
    assert on_merchant["event_id"] == on_phone[1]["event_id"]


async def test_courier_location_reaches_the_customer_on_another_instance(
    second_app: FastAPI,
    client: AsyncClient,
    db_session: AsyncSession,
    redis: Redis,
    parties: Parties,
    other: Parties,
    connect: Connect,
    auth_headers: Callable[[User], dict[str, str]],
) -> None:
    order = await insert_order(
        db_session, parties.customer, parties.merchant, courier=parties.courier
    )
    await advance(db_session, parties, order.id, S.PICKED_UP)
    recorded_at = datetime.now(UTC) - timedelta(seconds=1)
    async with (
        connect(parties.customer, on=second_app) as customer,
        connect(other.customer, on=second_app) as stranger,
    ):
        await relay(db_session, redis)
        await _drain(customer)

        # The courier's app talks to the first instance.
        response = await client.post(
            LOCATION_URL,
            json={
                "lat": 8.5414,
                "lng": 39.2689,
                "accuracy_m": 12,
                "recorded_at": recorded_at.isoformat(),
            },
            headers=auth_headers(parties.courier_user),
        )
        assert response.status_code == 200, response.text
        assert response.json()["accepted"] is True

        location = await customer.receive_event()
        await stranger.assert_silent()

    assert location["type"] == "courier.location"
    assert location["event_id"] is not None
    assert location["data"] == {
        "order_id": str(order.id),
        "lat": 8.5414,
        "lng": 39.2689,
        "recorded_at": recorded_at.isoformat(),
    }


async def test_courier_location_is_sent_at_most_every_five_seconds(
    db_session: AsyncSession, redis: Redis, parties: Parties, connect: Connect
) -> None:
    order = await insert_order(
        db_session, parties.customer, parties.merchant, courier=parties.courier
    )
    await advance(db_session, parties, order.id, S.ON_THE_WAY)
    now = datetime.now(UTC)

    async def publish() -> bool:
        return await service.publish_courier_location(
            db_session, redis, parties.courier.id, lat=8.54, lng=39.27, recorded_at=now, now=now
        )

    async with connect(parties.customer) as customer:
        await relay(db_session, redis)
        await _drain(customer)

        assert await publish() is True
        assert await publish() is False
        await customer.receive_event()
        await customer.assert_silent()

    ttl = await redis.ttl(f"rt:courier_location:{order.id}")
    assert 0 < ttl <= service.LOCATION_INTERVAL_SECONDS


async def test_courier_location_is_not_shared_before_pickup(
    db_session: AsyncSession, redis: Redis, parties: Parties, connect: Connect
) -> None:
    order = await insert_order(
        db_session, parties.customer, parties.merchant, courier=parties.courier
    )
    await advance(db_session, parties, order.id, S.READY_FOR_PICKUP)
    now = datetime.now(UTC)

    async with connect(parties.customer) as customer:
        await relay(db_session, redis)
        await _drain(customer)

        sent = await service.publish_courier_location(
            db_session, redis, parties.courier.id, lat=8.54, lng=39.27, recorded_at=now, now=now
        )

        assert sent is False
        await customer.assert_silent()
