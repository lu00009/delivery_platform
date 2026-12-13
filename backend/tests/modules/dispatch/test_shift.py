"""POST /courier/online, /courier/offline and /courier/location."""

from datetime import datetime, timedelta

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.browse.router import utc_now
from app.modules.couriers.models import CourierStatus
from app.modules.dispatch.geo import CourierGeo
from app.modules.dispatch.models import OfferStatus
from app.modules.dispatch.start import ADVANCE_TASK
from app.modules.orders.models import OrderStatus
from app.modules.users.models import UserRole
from tests.conftest import SentTask
from tests.factories import UserFactory
from tests.modules.couriers.helpers import insert_courier
from tests.modules.dispatch.conftest import Headers
from tests.modules.dispatch.helpers import (
    COURIER_URL,
    accepted_order,
    admin_order_url,
    assign_through_offer,
    fresh_courier,
    geo_members,
    north_of_merchant,
    offers_of,
    put_on_shift,
    run,
)
from tests.modules.orders.helpers import Parties, error_code

ONLINE, OFFLINE, LOCATION = (f"{COURIER_URL}/{p}" for p in ("online", "offline", "location"))


@pytest.fixture(autouse=True)
def pinned_clock(app: FastAPI, now: datetime) -> None:
    app.dependency_overrides[utc_now] = lambda: now


def location(at: datetime, *, km: float = 1.0, accuracy_m: float = 12.0) -> dict[str, object]:
    latitude, longitude = north_of_merchant(km)
    return {
        "lat": latitude,
        "lng": longitude,
        "accuracy_m": accuracy_m,
        "recorded_at": at.isoformat(),
    }


# ---------------------------------------------------------------------------
# Online / offline


async def test_go_online(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    geo: CourierGeo,
    redis: Redis,
    auth_headers: Headers,
    now: datetime,
) -> None:
    await put_on_shift(db_session, geo, parties.courier, km=1, seen_at=now, online=False)
    await redis.delete("couriers:online")

    response = await client.post(ONLINE, headers=auth_headers(parties.courier_user))

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["is_online"] is True
    assert body["dispatchable"] is True
    assert body["active_order_id"] is None
    assert (await fresh_courier(db_session, parties.courier.id)).is_online
    # The stored, fresh location goes back into the GEO set.
    assert str(parties.courier.id) in await geo_members(redis)


async def test_online_without_a_fresh_location_is_not_dispatchable(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    response = await client.post(ONLINE, headers=auth_headers(parties.courier_user))

    assert response.status_code == 200, response.text
    assert response.json()["is_online"] is True
    assert response.json()["dispatchable"] is False


@pytest.mark.parametrize("url", [ONLINE, OFFLINE])
async def test_only_approved_couriers_change_shift(
    client: AsyncClient,
    db_session: AsyncSession,
    user_factory: UserFactory,
    auth_headers: Headers,
    url: str,
) -> None:
    user = await user_factory(role=UserRole.COURIER)
    await insert_courier(db_session, user, status=CourierStatus.SUBMITTED, with_documents=False)

    response = await client.post(url, headers=auth_headers(user))

    assert response.status_code == 409
    assert error_code(response) == "INVALID_COURIER_STATUS"


@pytest.mark.parametrize("url", [ONLINE, OFFLINE])
async def test_shift_without_a_courier_profile_is_404(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers, url: str
) -> None:
    user = await user_factory(role=UserRole.COURIER)

    response = await client.post(url, headers=auth_headers(user))

    assert response.status_code == 404
    assert error_code(response) == "COURIER_NOT_FOUND"


@pytest.mark.parametrize("url", [ONLINE, OFFLINE, LOCATION])
async def test_shift_needs_authentication(client: AsyncClient, url: str) -> None:
    response = await client.post(url, json={})

    assert response.status_code == 401


@pytest.mark.parametrize("url", [ONLINE, OFFLINE, LOCATION])
@pytest.mark.parametrize("role", [UserRole.CUSTOMER, UserRole.MERCHANT_OWNER, UserRole.ADMIN])
async def test_shift_is_for_couriers_only(
    client: AsyncClient,
    user_factory: UserFactory,
    auth_headers: Headers,
    now: datetime,
    url: str,
    role: UserRole,
) -> None:
    user = await user_factory(role=role)

    response = await client.post(url, json=location(now), headers=auth_headers(user))

    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"


async def test_go_offline_declines_the_open_offer(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    geo: CourierGeo,
    redis: Redis,
    auth_headers: Headers,
    now: datetime,
    sent_tasks: list[SentTask],
) -> None:
    await put_on_shift(db_session, geo, parties.courier, km=1, seen_at=now)
    order = await accepted_order(db_session, parties)
    await run(db_session, geo, order.id, now)
    sent_tasks.clear()

    response = await client.post(OFFLINE, headers=auth_headers(parties.courier_user))

    assert response.status_code == 200, response.text
    assert response.json()["is_online"] is False
    [offer] = await offers_of(db_session, order.id)
    assert (offer.status, offer.decline_reason) == (OfferStatus.DECLINED, "COURIER_OFFLINE")
    # The order moves on to the next courier.
    assert sent_tasks == [SentTask(ADVANCE_TASK, (str(order.id),), None)]
    assert str(parties.courier.id) not in await geo_members(redis)


async def test_cannot_go_offline_with_an_active_delivery(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    geo: CourierGeo,
    auth_headers: Headers,
    now: datetime,
) -> None:
    order = await accepted_order(db_session, parties)
    await put_on_shift(db_session, geo, parties.courier, km=1, seen_at=now)
    await assign_through_offer(
        db_session, geo, order.id, parties.courier, parties.courier_user, now
    )

    response = await client.post(OFFLINE, headers=auth_headers(parties.courier_user))

    assert response.status_code == 409
    assert error_code(response) == "ACTIVE_DELIVERY_IN_PROGRESS"
    assert response.json()["error"]["details"]["order_id"] == str(order.id)
    assert (await fresh_courier(db_session, parties.courier.id)).is_online


async def test_can_go_offline_once_the_delivery_is_marked_failed(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    geo: CourierGeo,
    auth_headers: Headers,
    now: datetime,
) -> None:
    order = await accepted_order(db_session, parties)
    await put_on_shift(db_session, geo, parties.courier, km=1, seen_at=now)
    await assign_through_offer(
        db_session, geo, order.id, parties.courier, parties.courier_user, now
    )
    failed = await client.post(
        admin_order_url(order.id, "fail"),
        json={"reason": "Courier had an accident"},
        headers=auth_headers(parties.admin),
    )
    assert failed.status_code == 200, failed.text
    assert failed.json()["status"] == OrderStatus.FAILED

    response = await client.post(OFFLINE, headers=auth_headers(parties.courier_user))

    assert response.status_code == 200, response.text
    courier = await fresh_courier(db_session, parties.courier.id)
    assert (courier.is_online, courier.current_order_count) == (False, 0)


# ---------------------------------------------------------------------------
# Location


async def test_location_is_stored_and_put_in_the_geo_set(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    geo: CourierGeo,
    redis: Redis,
    auth_headers: Headers,
    now: datetime,
) -> None:
    await put_on_shift(db_session, geo, parties.courier, km=3, seen_at=now - timedelta(minutes=5))
    await redis.delete("couriers:online")

    response = await client.post(
        LOCATION, json=location(now, km=1), headers=auth_headers(parties.courier_user)
    )

    assert response.status_code == 200, response.text
    assert response.json() == {
        "accepted": True,
        "ignored_reason": None,
        "last_location_at": now.isoformat().replace("+00:00", "Z"),
    }
    courier = await fresh_courier(db_session, parties.courier.id)
    assert courier.last_location_at == now
    [hit] = await geo.nearby(*north_of_merchant(1), radius_m=50, limit=5)
    assert hit.courier_id == parties.courier.id


async def test_location_while_offline_is_stored_but_not_in_the_geo_set(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    redis: Redis,
    auth_headers: Headers,
    now: datetime,
) -> None:
    response = await client.post(
        LOCATION, json=location(now), headers=auth_headers(parties.courier_user)
    )

    assert response.status_code == 200, response.text
    assert (await fresh_courier(db_session, parties.courier.id)).last_location_at == now
    assert await geo_members(redis) == set()


async def test_an_older_point_is_ignored(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    geo: CourierGeo,
    auth_headers: Headers,
    now: datetime,
) -> None:
    await put_on_shift(db_session, geo, parties.courier, km=1, seen_at=now)

    response = await client.post(
        LOCATION,
        json=location(now - timedelta(seconds=5), km=2),
        headers=auth_headers(parties.courier_user),
    )

    assert response.status_code == 200, response.text
    assert response.json()["accepted"] is False
    assert response.json()["ignored_reason"] == "STALE"
    [hit] = await geo.nearby(*north_of_merchant(1), radius_m=50, limit=5)
    assert hit.courier_id == parties.courier.id


async def test_an_inaccurate_point_is_ignored(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    auth_headers: Headers,
    now: datetime,
) -> None:
    response = await client.post(
        LOCATION, json=location(now, accuracy_m=100.5), headers=auth_headers(parties.courier_user)
    )

    assert response.status_code == 200, response.text
    assert response.json()["ignored_reason"] == "INACCURATE"
    assert (await fresh_courier(db_session, parties.courier.id)).last_location_at is None


async def test_a_future_point_counts_as_now(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    redis: Redis,
    auth_headers: Headers,
    now: datetime,
) -> None:
    response = await client.post(
        LOCATION,
        json=location(now + timedelta(minutes=10)),
        headers=auth_headers(parties.courier_user),
    )

    assert response.status_code == 200, response.text
    assert (await fresh_courier(db_session, parties.courier.id)).last_location_at == now


async def test_location_is_rate_limited_to_one_every_3_seconds(
    client: AsyncClient,
    parties: Parties,
    redis: Redis,
    auth_headers: Headers,
    now: datetime,
) -> None:
    headers = auth_headers(parties.courier_user)
    first = await client.post(LOCATION, json=location(now), headers=headers)
    second = await client.post(LOCATION, json=location(now), headers=headers)

    assert first.status_code == 200, first.text
    assert second.status_code == 429
    assert error_code(second) == "RATE_LIMITED"
    assert 1 <= second.json()["error"]["details"]["retry_after"] <= 3


@pytest.mark.parametrize(
    "body",
    [
        {"lat": 91, "lng": 39.27, "accuracy_m": 5, "recorded_at": "2026-12-13T10:00:00Z"},
        {"lat": 8.5, "lng": 39.27, "accuracy_m": -1, "recorded_at": "2026-12-13T10:00:00Z"},
        {"lat": 8.5, "lng": 39.27, "accuracy_m": 5, "recorded_at": "2026-12-13T10:00:00"},
        {"lat": 8.5, "lng": 39.27, "accuracy_m": 5},
        {"lat": 8.5, "lng": 39.27, "accuracy_m": 5, "recorded_at": "2026-12-13T10:00:00Z", "x": 1},
    ],
)
async def test_location_validation(
    client: AsyncClient,
    parties: Parties,
    redis: Redis,
    auth_headers: Headers,
    body: dict[str, object],
) -> None:
    response = await client.post(LOCATION, json=body, headers=auth_headers(parties.courier_user))

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_location_from_an_unapproved_courier_is_refused(
    client: AsyncClient,
    db_session: AsyncSession,
    user_factory: UserFactory,
    redis: Redis,
    auth_headers: Headers,
    now: datetime,
) -> None:
    user = await user_factory(role=UserRole.COURIER)
    await insert_courier(db_session, user, status=CourierStatus.SUSPENDED, with_documents=False)

    response = await client.post(LOCATION, json=location(now), headers=auth_headers(user))

    assert response.status_code == 409
    assert error_code(response) == "INVALID_COURIER_STATUS"
