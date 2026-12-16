"""FX5 safety sweeps: expired offers, the GEO set on suspension, expired idempotency keys."""

from collections.abc import Callable
from datetime import datetime, timedelta

from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.dispatch import service
from app.modules.dispatch.geo import CourierGeo
from app.modules.dispatch.models import OfferStatus
from app.modules.idempotency import service as idempotency_service
from app.modules.idempotency.models import IdempotencyKey
from app.modules.orders import state_machine
from app.modules.orders.models import OrderStatus
from app.modules.platform_settings.models import DEFAULT_VALUES
from app.modules.users.models import User
from tests.modules.couriers.helpers import admin_url
from tests.modules.dispatch.helpers import (
    accepted_order,
    add_courier,
    geo_members,
    later,
    offers_of,
    run,
)
from tests.modules.orders.helpers import Parties

Sessions = async_sessionmaker[AsyncSession]
OFFER_TIMEOUT = int(str(DEFAULT_VALUES["courier_offer_timeout_sec"]))


# ---------------------------------------------------------------------------
# 3. expired offers still "offered"


async def test_expired_offer_is_expired_and_dispatch_moves_on(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    parties: Parties,
    geo: CourierGeo,
    now: datetime,
) -> None:
    _, first = await add_courier(db_session, geo, km=1.0, seen_at=now)
    _, second = await add_courier(db_session, geo, km=2.0, seen_at=now)
    order = await accepted_order(db_session, parties)
    await run(db_session, geo, order.id, now)

    # Before the offer's time is up the sweep leaves it alone.
    assert await service.sweep_expired_offers(db_sessionmaker, geo, later(now, 1)) == 0
    # Its timer was lost; the sweep catches it.
    expiry = later(now, OFFER_TIMEOUT + 1)
    assert await service.sweep_expired_offers(db_sessionmaker, geo, expiry) == 1

    expired, current = await offers_of(db_session, order.id)
    assert (expired.courier_id, expired.status) == (first.id, OfferStatus.EXPIRED)
    assert (current.courier_id, current.status) == (second.id, OfferStatus.OFFERED)
    # Idempotent: the new offer is still in time.
    assert await service.sweep_expired_offers(db_sessionmaker, geo, expiry) == 0
    assert len(await offers_of(db_session, order.id)) == 2


async def test_expired_offer_of_an_order_no_longer_searching_is_expired(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    parties: Parties,
    geo: CourierGeo,
    now: datetime,
) -> None:
    await add_courier(db_session, geo, km=1.0, seen_at=now)
    order = await accepted_order(db_session, parties)
    await run(db_session, geo, order.id, now)
    await state_machine.transition(
        db_session, order.id, OrderStatus.FAILED, state_machine.Actor.system(), reason="Test"
    )

    await service.sweep_expired_offers(db_sessionmaker, geo, later(now, OFFER_TIMEOUT + 1))

    assert [o.status for o in await offers_of(db_session, order.id)] == [OfferStatus.EXPIRED]


# ---------------------------------------------------------------------------
# 6. suspension removes the courier from the GEO set at once


async def test_suspending_a_courier_removes_it_from_the_geo_set(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    geo: CourierGeo,
    redis: Redis,
    now: datetime,
    auth_headers: Callable[[User], dict[str, str]],
) -> None:
    _, courier = await add_courier(db_session, geo, km=1.0, seen_at=now)
    assert str(courier.id) in await geo_members(redis)

    response = await client.post(
        admin_url(courier.id, "suspend"), headers=auth_headers(parties.admin)
    )

    assert response.status_code == 200, response.text
    assert str(courier.id) not in await geo_members(redis)


# ---------------------------------------------------------------------------
# 5. expired idempotency keys


async def test_expired_idempotency_keys_are_deleted_in_batches(
    db_session: AsyncSession, db_sessionmaker: Sessions, parties: Parties, now: datetime
) -> None:
    def key(n: int, expires_at: datetime) -> IdempotencyKey:
        return IdempotencyKey(
            user_id=parties.customer.id,
            scope="test.sweep",
            key=f"k-{n}",
            request_hash="0" * 64,
            expires_at=expires_at,
        )

    db_session.add_all([key(n, now - timedelta(hours=1)) for n in range(5)])
    db_session.add(key(99, now + timedelta(hours=1)))
    await db_session.flush()

    deleted = await idempotency_service.purge_expired(db_sessionmaker, now, batch_size=2)

    assert deleted == 5
    left = await db_session.scalar(
        select(func.count()).select_from(IdempotencyKey).where(IdempotencyKey.scope == "test.sweep")
    )
    assert left == 1
    # Idempotent.
    assert await idempotency_service.purge_expired(db_sessionmaker, now, batch_size=2) == 0
