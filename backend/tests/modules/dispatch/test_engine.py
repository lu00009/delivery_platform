"""The dispatch engine (``service.advance``): who gets offered an order, and when.

Each test drives the engine by hand with an explicit clock, as the Celery
task and the beat sweep would.
"""

from datetime import datetime, timedelta

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.couriers.models import CourierStatus
from app.modules.dispatch import repository, service
from app.modules.dispatch.geo import CourierGeo
from app.modules.dispatch.models import OfferStatus
from app.modules.dispatch.start import ADVANCE_TASK
from app.modules.orders import state_machine
from app.modules.orders.models import DispatchStatus, OrderStatus
from app.modules.orders.state_machine import Actor
from app.modules.platform_settings.models import DEFAULT_VALUES
from tests.conftest import SentTask
from tests.modules.dispatch.helpers import (
    accepted_order,
    add_courier,
    assign_through_offer,
    event_types,
    fresh_order,
    geo_members,
    job_of,
    later,
    offers_of,
    run,
)
from tests.modules.orders.helpers import Parties

Outcome = service.Outcome
OFFER_TIMEOUT = int(str(DEFAULT_VALUES["courier_offer_timeout_sec"]))


def test_final_statuses_match_the_state_machine() -> None:
    assert repository.FINAL_STATUSES == state_machine.FINAL_STATUSES


async def test_accepting_an_order_starts_the_search(
    db_session: AsyncSession, parties: Parties, sent_tasks: list[SentTask]
) -> None:
    order = await accepted_order(db_session, parties)
    await db_session.commit()

    assert order.dispatch_status == DispatchStatus.SEARCHING
    job = await job_of(db_session, order.id)
    assert job.rounds == 0 and job.current_offer_id is None
    assert SentTask(ADVANCE_TASK, (str(order.id),), None) in sent_tasks


async def test_first_round_offers_the_nearest_dispatchable_courier(
    db_session: AsyncSession,
    parties: Parties,
    geo: CourierGeo,
    now: datetime,
    sent_tasks: list[SentTask],
) -> None:
    _, near = await add_courier(db_session, geo, km=1.0, seen_at=now)
    await add_courier(db_session, geo, km=2.0, seen_at=now)
    order = await accepted_order(db_session, parties)

    result = await run(db_session, geo, order.id, now)
    await db_session.commit()

    assert result.outcome == Outcome.OFFERED
    [offer] = await offers_of(db_session, order.id)
    assert offer.courier_id == near.id
    assert offer.status == OfferStatus.OFFERED
    assert offer.round == 1 and offer.radius_m == 5_000
    assert 1_000 <= offer.distance_m <= 1_200
    assert offer.expires_at == now + timedelta(seconds=OFFER_TIMEOUT)
    assert (await job_of(db_session, order.id)).current_offer_id == offer.id
    # Its own timer runs the engine again just after the offer expires.
    assert SentTask(ADVANCE_TASK, (str(order.id),), OFFER_TIMEOUT + 1) in sent_tasks
    assert "order.courier_offered" in await event_types(db_session, order.id)


async def test_an_open_offer_is_waited_for(
    db_session: AsyncSession, parties: Parties, geo: CourierGeo, now: datetime
) -> None:
    await add_courier(db_session, geo, km=1.0, seen_at=now)
    await add_courier(db_session, geo, km=2.0, seen_at=now)
    order = await accepted_order(db_session, parties)
    await run(db_session, geo, order.id, now)

    result = await run(db_session, geo, order.id, later(now, OFFER_TIMEOUT - 1))

    assert result.outcome == Outcome.WAITING
    assert len(await offers_of(db_session, order.id)) == 1


async def test_an_expired_offer_moves_on_to_the_next_courier(
    db_session: AsyncSession, parties: Parties, geo: CourierGeo, now: datetime
) -> None:
    _, first = await add_courier(db_session, geo, km=1.0, seen_at=now)
    _, second = await add_courier(db_session, geo, km=2.0, seen_at=now)
    order = await accepted_order(db_session, parties)
    await run(db_session, geo, order.id, now)

    expiry = later(now, OFFER_TIMEOUT)
    result = await run(db_session, geo, order.id, expiry)

    assert result.outcome == Outcome.OFFERED
    expired, current = await offers_of(db_session, order.id)
    assert (expired.courier_id, expired.status) == (first.id, OfferStatus.EXPIRED)
    assert expired.responded_at is None
    assert (current.courier_id, current.status, current.round) == (
        second.id,
        OfferStatus.OFFERED,
        2,
    )


async def test_a_courier_is_never_offered_the_same_order_twice(
    db_session: AsyncSession, parties: Parties, geo: CourierGeo, now: datetime
) -> None:
    await add_courier(db_session, geo, km=1.0, seen_at=now)
    order = await accepted_order(db_session, parties)
    await run(db_session, geo, order.id, now)

    # Still online and fresh, but already asked once.
    seen = later(now, OFFER_TIMEOUT)
    result = await run(db_session, geo, order.id, seen)

    assert result.outcome == Outcome.NO_COURIER
    [offer] = await offers_of(db_session, order.id)
    assert offer.status == OfferStatus.EXPIRED


async def test_a_stale_courier_is_not_offered(
    db_session: AsyncSession, parties: Parties, geo: CourierGeo, now: datetime
) -> None:
    """Online, but no location for over 2 minutes: treated as offline for dispatch."""
    await add_courier(db_session, geo, km=0.5, seen_at=now - timedelta(minutes=2, seconds=1))
    _, fresh = await add_courier(db_session, geo, km=3.0, seen_at=now - timedelta(seconds=110))
    order = await accepted_order(db_session, parties)

    await run(db_session, geo, order.id, now)

    [offer] = await offers_of(db_session, order.id)
    assert offer.courier_id == fresh.id


async def test_a_courier_going_stale_stops_getting_offers(
    db_session: AsyncSession, parties: Parties, geo: CourierGeo, redis: Redis, now: datetime
) -> None:
    """The same courier is offered one order while fresh and not the next once stale."""
    _, courier = await add_courier(db_session, geo, km=1.0, seen_at=now)
    first = await accepted_order(db_session, parties)
    await run(db_session, geo, first.id, now)
    [offer] = await offers_of(db_session, first.id)
    assert offer.courier_id == courier.id

    # Two and a half minutes on, without a location update: the first offer has expired too.
    second = await accepted_order(db_session, parties)
    result = await run(db_session, geo, second.id, later(now, 150))

    assert result.outcome == Outcome.NO_COURIER
    assert await offers_of(db_session, second.id) == []
    # Still online: stale only matters to dispatch; the GEO entry stays for the next ping.
    assert str(courier.id) in await geo_members(redis)


async def test_offline_unapproved_and_busy_couriers_are_skipped(
    db_session: AsyncSession,
    parties: Parties,
    geo: CourierGeo,
    redis: Redis,
    now: datetime,
) -> None:
    _, offline = await add_courier(db_session, geo, km=0.2, seen_at=now, online=False)
    busy_user, busy = await add_courier(db_session, geo, km=0.4, seen_at=now)
    _, available = await add_courier(db_session, geo, km=4.0, seen_at=now)
    # The busy courier is on another order.
    other = await accepted_order(db_session, parties)
    await assign_through_offer(db_session, geo, other.id, busy, busy_user, now)
    order = await accepted_order(db_session, parties)

    await run(db_session, geo, order.id, now)

    [offer] = await offers_of(db_session, order.id)
    assert offer.courier_id == available.id
    # An offline member is dropped from the GEO set.
    assert str(offline.id) not in await geo_members(redis)


async def test_three_rounds_at_5_km_then_the_radius_widens_to_8_km(
    db_session: AsyncSession, parties: Parties, geo: CourierGeo, now: datetime
) -> None:
    order = await accepted_order(db_session, parties)
    clock = now
    for round_ in (1, 2, 3):
        result = await run(db_session, geo, order.id, clock)
        assert result.outcome == Outcome.NO_COURIER, round_
        assert (await job_of(db_session, order.id)).rounds == round_
        # Before RETRY_INTERVAL the next round is not due.
        assert (await run(db_session, geo, order.id, later(clock, 29))).outcome == (Outcome.NOT_DUE)
        clock = later(clock, 30)
        if round_ == 3:
            # A courier 6.5 km away appears: rounds 1-3 could not have found them.
            _, far = await add_courier(db_session, geo, km=6.5, seen_at=clock)

    result = await run(db_session, geo, order.id, clock)

    assert result.outcome == Outcome.OFFERED
    assert result.offer is not None
    assert (result.offer.courier_id, result.offer.round, result.offer.radius_m) == (
        far.id,
        4,
        8_000,
    )


async def test_a_courier_beyond_5_km_is_not_offered_in_the_first_rounds(
    db_session: AsyncSession, parties: Parties, geo: CourierGeo, now: datetime
) -> None:
    await add_courier(db_session, geo, km=6.5, seen_at=now)
    order = await accepted_order(db_session, parties)

    result = await run(db_session, geo, order.id, now)

    assert result.outcome == Outcome.NO_COURIER


async def test_after_15_minutes_without_a_courier_the_order_needs_attention(
    db_session: AsyncSession, parties: Parties, geo: CourierGeo, now: datetime
) -> None:
    order = await accepted_order(db_session, parties)
    started = (await job_of(db_session, order.id)).started_at

    await run(db_session, geo, order.id, started + timedelta(minutes=14, seconds=59))
    assert not (await fresh_order(db_session, order.id)).needs_attention

    flagged_at = started + timedelta(minutes=15)
    result = await run(db_session, geo, order.id, flagged_at)

    order = await fresh_order(db_session, order.id)
    assert order.needs_attention
    assert order.needs_attention_reason == "NO_COURIER_FOUND"
    assert order.needs_attention_at == flagged_at
    # Never cancelled automatically: still accepted and still searching.
    assert order.status == OrderStatus.ACCEPTED
    assert order.dispatch_status == DispatchStatus.SEARCHING
    # Flagged even on a run where no round is due (the last one was a second ago).
    assert result.outcome == Outcome.NOT_DUE
    assert "order.needs_attention" in await event_types(db_session, order.id)

    # A courier who turns up later still gets the offer.
    seen = later(flagged_at, 30)
    _, courier = await add_courier(db_session, geo, km=1.0, seen_at=seen)
    result = await run(db_session, geo, order.id, seen)
    assert result.offer is not None and result.offer.courier_id == courier.id


async def test_the_engine_stops_and_withdraws_the_offer_when_the_order_is_cancelled(
    db_session: AsyncSession, parties: Parties, geo: CourierGeo, now: datetime
) -> None:
    await add_courier(db_session, geo, km=1.0, seen_at=now)
    order = await accepted_order(db_session, parties)
    await run(db_session, geo, order.id, now)
    await state_machine.transition(
        db_session, order.id, OrderStatus.CANCELLED, Actor.from_user(parties.owner), reason="x"
    )

    result = await run(db_session, geo, order.id, later(now, 1))

    assert result.outcome == Outcome.STOPPED
    [offer] = await offers_of(db_session, order.id)
    assert offer.status == OfferStatus.EXPIRED


async def test_an_assigned_order_is_left_alone(
    db_session: AsyncSession, parties: Parties, geo: CourierGeo, now: datetime
) -> None:
    user, courier = await add_courier(db_session, geo, km=1.0, seen_at=now)
    order = await accepted_order(db_session, parties)
    await assign_through_offer(db_session, geo, order.id, courier, user, now)

    result = await run(db_session, geo, order.id, later(now, 300))

    assert result.outcome == Outcome.STOPPED


async def test_the_sweep_runs_every_order_still_searching(
    db_sessionmaker: async_sessionmaker[AsyncSession],
    db_session: AsyncSession,
    parties: Parties,
    geo: CourierGeo,
    now: datetime,
) -> None:
    _, first = await add_courier(db_session, geo, km=1.0, seen_at=now)
    _, second = await add_courier(db_session, geo, km=1.5, seen_at=now)
    orders = [await accepted_order(db_session, parties) for _ in range(2)]
    await db_session.commit()

    done = await service.sweep(db_sessionmaker, geo, clock=lambda: now)

    assert done >= 2
    offered = {(await offers_of(db_session, o.id))[0].courier_id for o in orders}
    assert offered == {first.id, second.id}


async def test_a_suspended_courier_left_in_the_geo_set_is_never_offered(
    db_session: AsyncSession, parties: Parties, geo: CourierGeo, redis: Redis, now: datetime
) -> None:
    _, courier = await add_courier(db_session, geo, km=1.0, seen_at=now)
    # Suspending does not touch Redis: the GEO entry is left behind.
    courier.status = CourierStatus.SUSPENDED
    courier.is_online = False
    await db_session.flush()
    order = await accepted_order(db_session, parties)

    result = await run(db_session, geo, order.id, now)

    assert result.outcome == Outcome.NO_COURIER
    assert str(courier.id) not in await geo_members(redis)
