"""At most three connections per user across instances; ping / pong keeps a connection alive."""

import pytest
from fastapi import FastAPI

from app.core.config import Settings
from app.modules.realtime.hub import Hub
from app.modules.users.models import UserRole
from tests.factories import UserFactory
from tests.modules.realtime.conftest import Connect


async def test_fourth_connection_is_refused_across_instances(
    app: FastAPI, second_app: FastAPI, connect: Connect, user_factory: UserFactory
) -> None:
    user = await user_factory(role=UserRole.CUSTOMER)
    async with connect(user) as first, connect(user), connect(user, on=second_app):
        async with connect(user, on=second_app) as fourth:
            assert await fourth.expect_close() == 4429

        await first.disconnect()  # frees a slot
        async with connect(user, on=second_app) as again:
            await again.assert_silent()
            assert again.close_code is None
            assert second_app.state.realtime_hub.connection_count == 2


async def test_other_users_are_not_limited_by_someone_elses_connections(
    connect: Connect, user_factory: UserFactory
) -> None:
    busy = await user_factory(role=UserRole.CUSTOMER)
    other = await user_factory(role=UserRole.CUSTOMER)
    async with connect(busy), connect(busy), connect(busy), connect(other) as ws:
        await ws.assert_silent()
        assert ws.close_code is None


@pytest.fixture
def fast_hub(app: FastAPI, settings: Settings) -> Hub:
    """Ping every 0.1 s; drop after 0.35 s without a pong."""
    hub = Hub(settings.redis_url, ping_interval=0.1, pong_timeout=0.35)
    app.state.realtime_hub = hub  # the app fixture stops it
    return hub


async def test_server_pings_and_a_client_that_answers_stays_connected(
    fast_hub: Hub, connect: Connect, user_factory: UserFactory
) -> None:
    user = await user_factory(role=UserRole.CUSTOMER)
    async with connect(user) as ws:
        for _ in range(6):  # 0.6 s, well past the pong timeout
            ping = await ws.receive()
            assert ping["type"] == "ping"
            assert ping["event_id"] is None
            await ws.send_json({"type": "pong"})
        assert ws.close_code is None


async def test_client_that_does_not_answer_is_dropped(
    fast_hub: Hub, connect: Connect, user_factory: UserFactory
) -> None:
    user = await user_factory(role=UserRole.CUSTOMER)
    async with connect(user) as ws:
        await ws.send_json({"type": "hello"})  # anything but a pong does not count

        assert await ws.expect_close() == 4408
    assert fast_hub.connection_count == 0


async def test_slow_client_is_closed_instead_of_buffering_forever(
    app: FastAPI, settings: Settings, connect: Connect, user_factory: UserFactory
) -> None:
    hub = Hub(settings.redis_url, send_queue_size=2)
    app.state.realtime_hub = hub
    user = await user_factory(role=UserRole.CUSTOMER)
    async with connect(user) as ws:
        # The in-process socket never blocks on send, so fill the queue directly,
        # as a burst of events would for a client on a stalled network.
        (connection,) = hub._connections
        for _ in range(3):
            connection.offer("{}")

        assert await ws.expect_close() == 1013
