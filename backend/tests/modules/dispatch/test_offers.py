"""GET /courier/offers/current, POST /courier/offers/{id}/accept and /decline."""

import uuid
from datetime import datetime, timedelta

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.browse.router import utc_now
from app.modules.dispatch.geo import CourierGeo
from app.modules.dispatch.models import DeliveryOffer, OfferStatus
from app.modules.dispatch.start import ADVANCE_TASK
from app.modules.orders.models import DispatchStatus, OrderStatus
from app.modules.platform_settings.models import DEFAULT_VALUES
from app.modules.users.models import UserRole
from tests.conftest import SentTask
from tests.factories import UserFactory
from tests.modules.dispatch.conftest import Headers
from tests.modules.dispatch.helpers import (
    COURIER_URL,
    accepted_order,
    add_courier,
    event_types,
    fresh_courier,
    fresh_order,
    offer_url,
    offers_of,
    put_on_shift,
    run,
    to_status,
)
from tests.modules.orders.helpers import Parties, error_code

CURRENT = f"{COURIER_URL}/offers/current"
OFFER_TIMEOUT = int(str(DEFAULT_VALUES["courier_offer_timeout_sec"]))
DECLINE = {"reason": "Too far for my bicycle"}


@pytest.fixture(autouse=True)
def pinned_clock(app: FastAPI, now: datetime) -> None:
    app.dependency_overrides[utc_now] = lambda: now


@pytest.fixture
async def offer(
    db_session: AsyncSession, parties: Parties, geo: CourierGeo, now: datetime
) -> DeliveryOffer:
    """The order offered to ``parties.courier``, made at ``now``."""
    await put_on_shift(db_session, geo, parties.courier, km=1, seen_at=now)
    order = await accepted_order(db_session, parties)
    result = await run(db_session, geo, order.id, now)
    assert result.offer is not None
    return result.offer


# ---------------------------------------------------------------------------
# Current offer


async def test_current_offer(
    client: AsyncClient, parties: Parties, offer: DeliveryOffer, auth_headers: Headers
) -> None:
    response = await client.get(CURRENT, headers=auth_headers(parties.courier_user))

    assert response.status_code == 200, response.text
    body = response.json()["offer"]
    assert body["id"] == str(offer.id)
    assert body["order_id"] == str(offer.order_id)
    assert body["status"] == "offered"
    assert body["seconds_left"] == OFFER_TIMEOUT
    assert body["merchant"]["name"] == parties.merchant.name
    # The drop-off point only: no address before the courier has the order.
    assert body["drop_off"] == {"latitude": pytest.approx(8.55), "longitude": pytest.approx(39.27)}
    assert body["distance_to_merchant_m"] == offer.distance_m
    assert body["courier_earning_santim"] == 4_000
    assert body["item_count"] == 2


async def test_no_current_offer(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    response = await client.get(CURRENT, headers=auth_headers(parties.courier_user))

    assert response.status_code == 200, response.text
    assert response.json() == {"offer": None}


async def test_an_expired_offer_is_not_current(
    client: AsyncClient,
    app: FastAPI,
    parties: Parties,
    offer: DeliveryOffer,
    auth_headers: Headers,
) -> None:
    app.dependency_overrides[utc_now] = lambda: offer.expires_at

    response = await client.get(CURRENT, headers=auth_headers(parties.courier_user))

    assert response.json() == {"offer": None}


async def test_another_couriers_offer_is_not_current(
    client: AsyncClient,
    db_session: AsyncSession,
    geo: CourierGeo,
    offer: DeliveryOffer,
    auth_headers: Headers,
    now: datetime,
) -> None:
    other_user, _ = await add_courier(db_session, geo, km=9, seen_at=now)

    response = await client.get(CURRENT, headers=auth_headers(other_user))

    assert response.json() == {"offer": None}


async def test_current_offer_needs_authentication(client: AsyncClient) -> None:
    assert (await client.get(CURRENT)).status_code == 401


@pytest.mark.parametrize("role", [UserRole.CUSTOMER, UserRole.MERCHANT_OWNER, UserRole.ADMIN])
async def test_current_offer_is_for_couriers_only(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers, role: UserRole
) -> None:
    response = await client.get(CURRENT, headers=auth_headers(await user_factory(role=role)))

    assert response.status_code == 403


# ---------------------------------------------------------------------------
# Accept


async def test_accept_assigns_the_courier(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    offer: DeliveryOffer,
    auth_headers: Headers,
) -> None:
    response = await client.post(
        offer_url(offer.id, "accept"), headers=auth_headers(parties.courier_user)
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["order_id"] == str(offer.order_id)
    assert body["status"] == "accepted"
    assert body["dispatch_status"] == "assigned"
    assert body["customer_phone"] is None  # only once picked up
    order = await fresh_order(db_session, offer.order_id)
    assert (order.courier_id, order.dispatch_status) == (
        parties.courier.id,
        DispatchStatus.ASSIGNED,
    )
    assert order.status == OrderStatus.ACCEPTED  # the merchant is still preparing
    [stored] = await offers_of(db_session, offer.order_id)
    assert stored.status == OfferStatus.ACCEPTED and stored.responded_at is not None
    assert (await fresh_courier(db_session, parties.courier.id)).current_order_count == 1
    assert "order.courier_assigned" in await event_types(db_session, offer.order_id)


async def test_accepting_a_ready_order_moves_it_to_courier_assigned(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    offer: DeliveryOffer,
    auth_headers: Headers,
) -> None:
    await to_status(db_session, parties, offer.order_id, OrderStatus.READY_FOR_PICKUP)

    response = await client.post(
        offer_url(offer.id, "accept"), headers=auth_headers(parties.courier_user)
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "courier_assigned"


async def test_accepting_an_expired_offer_is_refused(
    client: AsyncClient,
    app: FastAPI,
    db_session: AsyncSession,
    parties: Parties,
    offer: DeliveryOffer,
    auth_headers: Headers,
) -> None:
    app.dependency_overrides[utc_now] = lambda: offer.expires_at

    response = await client.post(
        offer_url(offer.id, "accept"), headers=auth_headers(parties.courier_user)
    )

    assert response.status_code == 409
    assert error_code(response) == "OFFER_EXPIRED"
    assert (await fresh_order(db_session, offer.order_id)).courier_id is None


async def test_accepting_an_offer_the_engine_expired_is_refused(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    geo: CourierGeo,
    offer: DeliveryOffer,
    auth_headers: Headers,
    now: datetime,
) -> None:
    """The offer timed out and went to the next courier; a late accept loses."""
    await add_courier(db_session, geo, km=2, seen_at=now)
    await run(db_session, geo, offer.order_id, offer.expires_at)

    response = await client.post(
        offer_url(offer.id, "accept"), headers=auth_headers(parties.courier_user)
    )

    assert response.status_code == 409
    assert error_code(response) == "OFFER_EXPIRED"


async def test_accepting_after_another_courier_won_is_already_assigned(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    geo: CourierGeo,
    offer: DeliveryOffer,
    auth_headers: Headers,
    now: datetime,
) -> None:
    rival_user, rival = await add_courier(db_session, geo, km=2, seen_at=now)
    db_session.add(
        DeliveryOffer(
            order_id=offer.order_id,
            courier_id=rival.id,
            round=1,
            radius_m=5_000,
            distance_m=2_000,
            expires_at=now + timedelta(seconds=OFFER_TIMEOUT),
        )
    )
    await db_session.flush()
    [_, rival_offer] = await offers_of(db_session, offer.order_id)
    won = await client.post(offer_url(rival_offer.id, "accept"), headers=auth_headers(rival_user))
    assert won.status_code == 200, won.text

    response = await client.post(
        offer_url(offer.id, "accept"), headers=auth_headers(parties.courier_user)
    )

    assert response.status_code == 409
    assert error_code(response) == "ALREADY_ASSIGNED"
    assert (await fresh_order(db_session, offer.order_id)).courier_id == rival.id


async def test_accepting_while_offline_is_refused(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    offer: DeliveryOffer,
    auth_headers: Headers,
) -> None:
    parties.courier.is_online = False
    await db_session.flush()

    response = await client.post(
        offer_url(offer.id, "accept"), headers=auth_headers(parties.courier_user)
    )

    assert response.status_code == 409
    assert error_code(response) == "COURIER_NOT_AVAILABLE"


async def test_accepting_an_order_that_was_cancelled_is_refused(
    client: AsyncClient,
    parties: Parties,
    offer: DeliveryOffer,
    auth_headers: Headers,
) -> None:
    cancelled = await client.post(
        f"/api/v1/admin/orders/{offer.order_id}/cancel",
        json={"reason": "Customer called", "refund": "full"},
        headers=auth_headers(parties.admin),
    )
    assert cancelled.status_code == 200, cancelled.text

    response = await client.post(
        offer_url(offer.id, "accept"), headers=auth_headers(parties.courier_user)
    )

    assert response.status_code == 409
    assert error_code(response) == "OFFER_EXPIRED"


@pytest.mark.parametrize("action", ["accept", "decline"])
async def test_another_couriers_offer_is_404(
    client: AsyncClient,
    db_session: AsyncSession,
    geo: CourierGeo,
    offer: DeliveryOffer,
    auth_headers: Headers,
    now: datetime,
    action: str,
) -> None:
    other_user, _ = await add_courier(db_session, geo, km=9, seen_at=now)

    response = await client.post(
        offer_url(offer.id, action), json=DECLINE, headers=auth_headers(other_user)
    )

    assert response.status_code == 404
    assert error_code(response) == "OFFER_NOT_FOUND"


@pytest.mark.parametrize("action", ["accept", "decline"])
async def test_missing_offer_is_404(
    client: AsyncClient, parties: Parties, auth_headers: Headers, action: str
) -> None:
    response = await client.post(
        offer_url(uuid.uuid4(), action), json=DECLINE, headers=auth_headers(parties.courier_user)
    )

    assert response.status_code == 404
    assert error_code(response) == "OFFER_NOT_FOUND"


@pytest.mark.parametrize("action", ["accept", "decline"])
async def test_offer_actions_need_authentication(client: AsyncClient, action: str) -> None:
    response = await client.post(offer_url(uuid.uuid4(), action), json=DECLINE)

    assert response.status_code == 401


@pytest.mark.parametrize("action", ["accept", "decline"])
@pytest.mark.parametrize("role", [UserRole.CUSTOMER, UserRole.MERCHANT_OWNER, UserRole.ADMIN])
async def test_offer_actions_are_for_couriers_only(
    client: AsyncClient,
    user_factory: UserFactory,
    offer: DeliveryOffer,
    auth_headers: Headers,
    action: str,
    role: UserRole,
) -> None:
    response = await client.post(
        offer_url(offer.id, action),
        json=DECLINE,
        headers=auth_headers(await user_factory(role=role)),
    )

    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"


@pytest.mark.parametrize("action", ["accept", "decline"])
async def test_offer_id_must_be_a_uuid(
    client: AsyncClient, parties: Parties, auth_headers: Headers, action: str
) -> None:
    response = await client.post(
        f"{COURIER_URL}/offers/not-a-uuid/{action}",
        json=DECLINE,
        headers=auth_headers(parties.courier_user),
    )

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


# ---------------------------------------------------------------------------
# Decline


async def test_decline_moves_the_order_on(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    geo: CourierGeo,
    offer: DeliveryOffer,
    auth_headers: Headers,
    now: datetime,
    sent_tasks: list[SentTask],
) -> None:
    _, next_courier = await add_courier(db_session, geo, km=2, seen_at=now)
    sent_tasks.clear()

    response = await client.post(
        offer_url(offer.id, "decline"), json=DECLINE, headers=auth_headers(parties.courier_user)
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "declined"
    [stored] = await offers_of(db_session, offer.order_id)
    assert (stored.status, stored.decline_reason) == (OfferStatus.DECLINED, DECLINE["reason"])
    assert sent_tasks == [SentTask(ADVANCE_TASK, (str(offer.order_id),), None)]

    # The run that task makes offers the next courier at once.
    result = await run(db_session, geo, offer.order_id, now + timedelta(seconds=1))
    assert result.offer is not None and result.offer.courier_id == next_courier.id


async def test_declining_twice_is_refused(
    client: AsyncClient, parties: Parties, offer: DeliveryOffer, auth_headers: Headers
) -> None:
    headers = auth_headers(parties.courier_user)
    assert (
        await client.post(offer_url(offer.id, "decline"), json=DECLINE, headers=headers)
    ).status_code == 200

    response = await client.post(offer_url(offer.id, "decline"), json=DECLINE, headers=headers)

    assert response.status_code == 409
    assert error_code(response) == "OFFER_EXPIRED"


@pytest.mark.parametrize(
    "body", [{}, {"reason": ""}, {"reason": "x" * 201}, {"reason": "ok", "x": 1}]
)
async def test_decline_validation(
    client: AsyncClient,
    parties: Parties,
    offer: DeliveryOffer,
    auth_headers: Headers,
    body: dict[str, object],
) -> None:
    response = await client.post(
        offer_url(offer.id, "decline"), json=body, headers=auth_headers(parties.courier_user)
    )

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"
