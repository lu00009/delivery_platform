"""Finding a courier for a paid parcel: vehicle matching, the offer, accept and decline."""

import json
from collections.abc import Callable

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.couriers.models import VehicleType
from app.modules.dispatch.geo import CourierGeo
from app.modules.dispatch.jobs import RETRY_INTERVAL, Outcome
from app.modules.dispatch.models import OfferStatus
from app.modules.parcels import event_types as parcel_events
from app.modules.parcels.models import ParcelStatus
from app.modules.payments.providers import FakeProvider
from app.modules.users.models import User
from tests.modules.parcels.flow.helpers import (
    COURIER_URL,
    CURRENT_PARCEL_URL,
    NOW,
    PARCEL_OFFER_URL,
    accept_through_api,
    add_courier,
    event_types,
    fresh_parcel,
    offer_url,
    offers_of,
    paid_parcel,
    run_engine,
)
from tests.modules.parcels.helpers import FAR_DROPOFF_POINT, error_code

Headers = Callable[[User], dict[str, str]]
S = ParcelStatus
V = VehicleType


async def test_the_offer_shows_areas_size_distance_and_earning_only(
    client: AsyncClient,
    db_session: AsyncSession,
    headers: dict[str, str],
    fake: FakeProvider,
    geo: CourierGeo,
    auth_headers: Headers,
) -> None:
    parcel_id = await paid_parcel(client, db_session, headers, fake)
    rider = await add_courier(db_session, geo, km=0.5)
    result = await run_engine(db_session, geo, parcel_id)
    assert result.outcome == Outcome.OFFERED and result.offer is not None

    response = await client.get(PARCEL_OFFER_URL, headers=auth_headers(rider.user))

    assert response.status_code == 200, response.text
    offer = response.json()["offer"]
    parcel = await fresh_parcel(db_session, parcel_id)
    assert offer["id"] == str(result.offer.id)
    assert offer["parcel_id"] == str(parcel_id)
    assert offer["size"] == "small"
    assert offer["distance_m"] == parcel.distance_m
    assert offer["courier_earning_santim"] == parcel.courier_earning_santim
    assert 400 <= offer["distance_to_pickup_m"] <= 700
    assert offer["pickup"]["area_name"] and offer["dropoff"]["area_name"]
    # Rounded to about a kilometre.
    assert offer["pickup"]["latitude"] == round(offer["pickup"]["latitude"], 2)
    # No address, name or phone before accepting.
    text = json.dumps(offer)
    for secret in (
        parcel.pickup_address_text,
        parcel.pickup_contact_phone,
        parcel.dropoff_address_text,
        parcel.recipient_phone,
        parcel.recipient_name,
        parcel.pickup_contact_name,
    ):
        assert secret not in text
    assert parcel_events.COURIER_OFFERED in await event_types(db_session, parcel_id)
    # The order offer endpoint does not show parcel offers.
    orders = await client.get(f"{COURIER_URL}/offers/current", headers=auth_headers(rider.user))
    assert orders.json() == {"offer": None}


async def test_accepting_assigns_the_courier_and_reveals_addresses_and_phones(
    client: AsyncClient,
    db_session: AsyncSession,
    headers: dict[str, str],
    fake: FakeProvider,
    geo: CourierGeo,
    auth_headers: Headers,
) -> None:
    parcel_id = await paid_parcel(client, db_session, headers, fake)
    rider = await add_courier(db_session, geo)
    rider_headers = auth_headers(rider.user)

    body = await accept_through_api(client, db_session, geo, parcel_id, rider, rider_headers)

    parcel = await fresh_parcel(db_session, parcel_id)
    assert (parcel.status, parcel.courier_id) == (S.COURIER_ASSIGNED, rider.courier.id)
    assert body["status"] == "courier_assigned"
    assert body["current_step"] == "go_to_pickup"
    assert body["pickup"]["address_text"] == parcel.pickup_address_text
    assert body["pickup"]["contact_phone"] == parcel.pickup_contact_phone
    assert body["dropoff"]["recipient_phone"] == parcel.recipient_phone
    assert body["pickup_code_attempts_left"] == 5
    assert parcel_events.COURIER_ASSIGNED in await event_types(db_session, parcel_id)
    current = await client.get(CURRENT_PARCEL_URL, headers=rider_headers)
    assert current.status_code == 200
    assert current.json()["id"] == str(parcel_id)
    no_offer = await client.get(PARCEL_OFFER_URL, headers=rider_headers)
    assert no_offer.json() == {"offer": None}


async def test_no_active_parcel_is_204(
    client: AsyncClient, db_session: AsyncSession, geo: CourierGeo, auth_headers: Headers
) -> None:
    rider = await add_courier(db_session, geo)

    response = await client.get(CURRENT_PARCEL_URL, headers=auth_headers(rider.user))

    assert response.status_code == 204


async def test_a_large_parcel_skips_a_nearer_bicycle(
    client: AsyncClient,
    db_session: AsyncSession,
    headers: dict[str, str],
    fake: FakeProvider,
    geo: CourierGeo,
) -> None:
    parcel_id = await paid_parcel(client, db_session, headers, fake, size="large")
    await add_courier(db_session, geo, vehicle=V.BICYCLE, km=0.2)
    await add_courier(db_session, geo, vehicle=V.ON_FOOT, km=0.3)
    car = await add_courier(db_session, geo, vehicle=V.CAR, km=2)

    result = await run_engine(db_session, geo, parcel_id)

    assert result.offer is not None and result.offer.courier_id == car.courier.id


async def test_on_foot_takes_a_small_parcel_within_the_limit(
    client: AsyncClient,
    db_session: AsyncSession,
    headers: dict[str, str],
    fake: FakeProvider,
    geo: CourierGeo,
) -> None:
    parcel_id = await paid_parcel(client, db_session, headers, fake)
    walker = await add_courier(db_session, geo, vehicle=V.ON_FOOT, km=0.2)

    result = await run_engine(db_session, geo, parcel_id)

    assert result.offer is not None and result.offer.courier_id == walker.courier.id


async def test_on_foot_is_never_offered_beyond_the_limit(
    client: AsyncClient,
    db_session: AsyncSession,
    headers: dict[str, str],
    fake: FakeProvider,
    geo: CourierGeo,
) -> None:
    parcel_id = await paid_parcel(client, db_session, headers, fake, dropoff=FAR_DROPOFF_POINT)
    await add_courier(db_session, geo, vehicle=V.ON_FOOT, km=0.2)

    result = await run_engine(db_session, geo, parcel_id)

    assert result.offer is None
    assert await offers_of(db_session, parcel_id) == []
    bicycle = await add_courier(db_session, geo, vehicle=V.BICYCLE, km=0.4)
    # The next round, after the pause that follows an empty one.
    retried = await run_engine(db_session, geo, parcel_id, NOW + RETRY_INTERVAL)
    assert retried.offer is not None and retried.offer.courier_id == bicycle.courier.id


async def test_declining_moves_on(
    client: AsyncClient,
    db_session: AsyncSession,
    headers: dict[str, str],
    fake: FakeProvider,
    geo: CourierGeo,
    auth_headers: Headers,
) -> None:
    parcel_id = await paid_parcel(client, db_session, headers, fake)
    rider = await add_courier(db_session, geo)
    result = await run_engine(db_session, geo, parcel_id)
    assert result.offer is not None

    response = await client.post(
        offer_url(result.offer.id, "decline"),
        json={"reason": "Too far"},
        headers=auth_headers(rider.user),
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "declined"
    (offer,) = await offers_of(db_session, parcel_id)
    assert offer.status == OfferStatus.DECLINED
    assert (await fresh_parcel(db_session, parcel_id)).status == S.SEARCHING_COURIER


async def test_offer_endpoints_check_auth_role_and_ownership(
    client: AsyncClient,
    db_session: AsyncSession,
    headers: dict[str, str],
    fake: FakeProvider,
    geo: CourierGeo,
    auth_headers: Headers,
) -> None:
    parcel_id = await paid_parcel(client, db_session, headers, fake)
    await add_courier(db_session, geo, km=0.3)
    other = await add_courier(db_session, geo, km=3)
    result = await run_engine(db_session, geo, parcel_id)
    assert result.offer is not None
    url = offer_url(result.offer.id, "accept")

    anonymous = await client.post(url)
    as_sender = await client.post(url, headers=headers)
    as_other = await client.post(url, headers=auth_headers(other.user))
    bad_decline = await client.post(
        offer_url(result.offer.id, "decline"), json={}, headers=auth_headers(other.user)
    )

    assert anonymous.status_code == 401
    assert as_sender.status_code == 403
    assert as_other.status_code == 404
    assert error_code(as_other) == "OFFER_NOT_FOUND"
    assert bad_decline.status_code == 422
    assert (await fresh_parcel(db_session, parcel_id)).courier_id is None


async def test_a_parcel_offer_cannot_be_taken_through_the_order_endpoint(
    client: AsyncClient,
    db_session: AsyncSession,
    headers: dict[str, str],
    fake: FakeProvider,
    geo: CourierGeo,
    auth_headers: Headers,
) -> None:
    parcel_id = await paid_parcel(client, db_session, headers, fake)
    rider = await add_courier(db_session, geo)
    result = await run_engine(db_session, geo, parcel_id)
    assert result.offer is not None

    response = await client.post(
        f"{COURIER_URL}/offers/{result.offer.id}/accept", headers=auth_headers(rider.user)
    )

    assert response.status_code == 404
    assert (await fresh_parcel(db_session, parcel_id)).courier_id is None


async def test_a_courier_with_a_parcel_is_busy_for_orders_and_parcels(
    client: AsyncClient,
    db_session: AsyncSession,
    headers: dict[str, str],
    fake: FakeProvider,
    geo: CourierGeo,
    auth_headers: Headers,
) -> None:
    first = await paid_parcel(client, db_session, headers, fake)
    rider = await add_courier(db_session, geo)
    await accept_through_api(client, db_session, geo, first, rider, auth_headers(rider.user))
    second = await paid_parcel(client, db_session, headers, fake)

    result = await run_engine(db_session, geo, second)

    assert result.offer is None  # the only courier is busy
