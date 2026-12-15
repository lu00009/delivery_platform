"""``GET /orders/{id}``: what the customer's tracking screen needs.

``can_cancel``, ``prep_ready_at``, ``courier`` (phone and position only while
the courier is on the order), ``payment`` and ``reviewed_targets``.
Validation, 401, 403 and 404 of this endpoint are in ``test_router.py``.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.addresses.repository import point
from app.modules.orders.models import Order, OrderStatus
from app.modules.reviews.models import Review, ReviewTarget
from app.modules.users.models import User
from tests.modules.orders.helpers import (
    Parties,
    advance,
    history_rows,
    insert_order,
    insert_parties,
    insert_succeeded_payment,
    order_url,
)

S = OrderStatus
Headers = Callable[[User], dict[str, str]]


@pytest.fixture
async def parties(db_session: AsyncSession) -> Parties:
    return await insert_parties(db_session)


@pytest.fixture
def headers(parties: Parties, auth_headers: Headers) -> dict[str, str]:
    return auth_headers(parties.customer)


async def _detail(client: AsyncClient, headers: dict[str, str], order: Order) -> dict[str, object]:
    response = await client.get(order_url(order.id), headers=headers)
    assert response.status_code == 200, response.text
    body: dict[str, object] = response.json()
    return body


@pytest.mark.parametrize(
    ("status", "cancellable"),
    [
        (S.PENDING_PAYMENT, True),
        (S.PAYMENT_CONFIRMED, True),
        (S.ACCEPTED, False),
        (S.ON_THE_WAY, False),
        (S.DELIVERED, False),
        (S.CANCELLED, False),
    ],
)
async def test_can_cancel_follows_the_transition_table(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    headers: dict[str, str],
    status: OrderStatus,
    cancellable: bool,
) -> None:
    order = await insert_order(
        db_session, parties.customer, parties.merchant, courier=parties.courier
    )
    await advance(db_session, parties, order.id, status)

    assert (await _detail(client, headers, order))["can_cancel"] is cancellable


async def test_prep_ready_at_is_acceptance_plus_the_estimate(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, headers: dict[str, str]
) -> None:
    order = await insert_order(db_session, parties.customer, parties.merchant)
    await advance(db_session, parties, order.id, S.PAYMENT_CONFIRMED)
    assert (await _detail(client, headers, order))["prep_ready_at"] is None

    await advance(db_session, parties, order.id, S.ACCEPTED)
    history = await history_rows(db_session, order.id)
    accepted = next(h for h in history if h.to_status == S.ACCEPTED)

    body = await _detail(client, headers, order)
    ready_at = datetime.fromisoformat(str(body["prep_ready_at"]))
    assert ready_at == accepted.created_at + timedelta(minutes=order.merchant_prep_min)


async def test_no_courier_until_dispatch_assigns_one(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, headers: dict[str, str]
) -> None:
    order = await insert_order(db_session, parties.customer, parties.merchant)
    assert (await _detail(client, headers, order))["courier"] is None


async def test_courier_card_while_on_the_way(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, headers: dict[str, str]
) -> None:
    order = await insert_order(
        db_session, parties.customer, parties.merchant, courier=parties.courier
    )
    await advance(db_session, parties, order.id, S.ON_THE_WAY)
    seen_at = datetime(2026, 12, 15, 9, 30, tzinfo=UTC)
    parties.courier.last_location = point(8.54, 39.26)
    parties.courier.last_location_at = seen_at
    await db_session.flush()

    card = (await _detail(client, headers, order))["courier"]

    assert isinstance(card, dict)
    assert card["full_name"] == "Chaltu Tadesse"
    assert card["vehicle_type"] == "motorbike"
    assert card["rating_avg"] is None
    assert card["rating_count"] == 0
    assert card["phone"] == parties.courier_user.phone
    assert card["latitude"] == pytest.approx(8.54)
    assert card["longitude"] == pytest.approx(39.26)
    assert datetime.fromisoformat(card["location_at"]) == seen_at


async def test_courier_phone_but_no_position_before_pickup(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, headers: dict[str, str]
) -> None:
    order = await insert_order(
        db_session, parties.customer, parties.merchant, courier=parties.courier
    )
    await advance(db_session, parties, order.id, S.COURIER_ASSIGNED)
    parties.courier.last_location = point(8.54, 39.26)
    parties.courier.last_location_at = datetime.now(UTC)
    await db_session.flush()

    card = (await _detail(client, headers, order))["courier"]

    assert isinstance(card, dict)
    assert card["phone"] == parties.courier_user.phone
    assert (card["latitude"], card["longitude"], card["location_at"]) == (None, None, None)


@pytest.mark.parametrize("status", [S.DELIVERED, S.FAILED])
async def test_courier_phone_and_position_are_hidden_once_final(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    headers: dict[str, str],
    status: OrderStatus,
) -> None:
    order = await insert_order(
        db_session, parties.customer, parties.merchant, courier=parties.courier
    )
    await advance(db_session, parties, order.id, S.ON_THE_WAY)
    await advance(db_session, parties, order.id, status)
    parties.courier.last_location = point(8.54, 39.26)
    await db_session.flush()

    card = (await _detail(client, headers, order))["courier"]

    # The name stays, so the customer can rate the courier.
    assert isinstance(card, dict)
    assert card["full_name"] == "Chaltu Tadesse"
    assert (card["phone"], card["latitude"], card["longitude"]) == (None, None, None)


async def test_payment_before_any_attempt(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, headers: dict[str, str]
) -> None:
    order = await insert_order(db_session, parties.customer, parties.merchant)

    assert (await _detail(client, headers, order))["payment"] == {
        "method": "telebirr",
        "provider": None,
        "status": None,
        "reference": None,
        "amount_santim": None,
        "paid_at": None,
    }


async def test_payment_reference_once_paid(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, headers: dict[str, str]
) -> None:
    order = await insert_order(db_session, parties.customer, parties.merchant)
    payment = await insert_succeeded_payment(db_session, order.checkout_group_id)

    paid = (await _detail(client, headers, order))["payment"]
    assert isinstance(paid, dict)
    assert paid["status"] == "succeeded"
    assert paid["provider"] == "fake"
    # No provider reference: our own tx_ref.
    assert paid["reference"] == payment.tx_ref
    assert paid["amount_santim"] == order.total_santim

    payment.provider_reference = "TB-778812"
    await db_session.flush()
    paid = (await _detail(client, headers, order))["payment"]
    assert isinstance(paid, dict)
    assert paid["reference"] == "TB-778812"


async def test_reviewed_targets(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, headers: dict[str, str]
) -> None:
    order = await insert_order(
        db_session, parties.customer, parties.merchant, courier=parties.courier
    )
    await advance(db_session, parties, order.id, S.DELIVERED)
    assert (await _detail(client, headers, order))["reviewed_targets"] == []

    db_session.add(
        Review(
            order_id=order.id,
            customer_id=parties.customer.id,
            target=ReviewTarget.COURIER,
            courier_id=parties.courier.id,
            rating=5,
        )
    )
    await db_session.flush()

    assert (await _detail(client, headers, order))["reviewed_targets"] == ["courier"]
