"""``GET /orders``, ``GET /orders/{id}`` and ``POST /orders/{id}/cancel``."""

from collections.abc import Callable

import pytest
from fastapi import FastAPI
from httpx import AsyncClient, Response
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.ids import uuid7
from app.modules.browse.router import utc_now
from app.modules.orders.models import ActorRole, Order, OrderStatus
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.checkout.helpers import (
    WEDNESDAY_10_00,
    add_to_cart,
    insert_address,
    insert_shop,
    insert_zone,
)
from tests.modules.checkout.helpers import place as place_checkout
from tests.modules.checkout.helpers import quote_id as checkout_quote_id
from tests.modules.orders.helpers import (
    ORDERS_URL,
    REASON,
    Parties,
    advance,
    error_code,
    event_rows,
    history_rows,
    insert_order,
    insert_parties,
    order_url,
)

S = OrderStatus
Headers = Callable[[User], dict[str, str]]


@pytest.fixture
async def parties(db_session: AsyncSession) -> Parties:
    return await insert_parties(db_session)


@pytest.fixture
async def order(db_session: AsyncSession, parties: Parties) -> Order:
    return await insert_order(
        db_session, parties.customer, parties.merchant, courier=parties.courier
    )


@pytest.fixture
def headers(parties: Parties, auth_headers: Headers) -> dict[str, str]:
    return auth_headers(parties.customer)


async def _cancel(
    client: AsyncClient, headers: dict[str, str], order_id: object, reason: str = REASON
) -> Response:
    return await client.post(
        order_url(order_id, "cancel"), json={"reason": reason}, headers=headers
    )


# ---------------------------------------------------------------------------
# GET /orders


async def test_list_returns_own_orders_newest_first(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, headers: dict[str, str]
) -> None:
    first = await insert_order(db_session, parties.customer, parties.merchant, total_santim=20_500)
    second = await insert_order(db_session, parties.customer, parties.merchant, total_santim=40_500)
    await advance(db_session, parties, second.id, S.PAYMENT_CONFIRMED)
    stranger = await insert_parties(db_session)
    await insert_order(db_session, stranger.customer, stranger.merchant)

    response = await client.get(ORDERS_URL, headers=headers)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["page"] == 1
    assert body["has_next"] is False
    # Same transaction, same created_at: the id (UUIDv7) breaks the tie.
    assert [o["id"] for o in body["items"]] == [str(second.id), str(first.id)]
    top = body["items"][0]
    assert top["status"] == "payment_confirmed"
    assert top["short_code"] == second.short_code
    assert top["merchant_name"] == "Adama Burger House"
    assert top["merchant_id"] == str(parties.merchant.id)
    assert top["item_count"] == 2
    assert top["total_santim"] == 40_500


async def test_list_is_paginated(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, headers: dict[str, str]
) -> None:
    orders = [await insert_order(db_session, parties.customer, parties.merchant) for _ in range(3)]

    page_one = await client.get(ORDERS_URL, params={"page_size": 2}, headers=headers)
    page_two = await client.get(ORDERS_URL, params={"page_size": 2, "page": 2}, headers=headers)

    assert page_one.json()["has_next"] is True
    assert page_two.json()["has_next"] is False
    ids = [o["id"] for o in page_one.json()["items"] + page_two.json()["items"]]
    assert ids == [str(o.id) for o in reversed(orders)]


async def test_list_is_empty_for_a_new_customer(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers
) -> None:
    newcomer = await user_factory(role=UserRole.CUSTOMER)
    response = await client.get(ORDERS_URL, headers=auth_headers(newcomer))
    assert response.status_code == 200
    assert response.json()["items"] == []


@pytest.mark.parametrize("params", [{"page_size": 0}, {"page_size": 51}, {"page": 0}])
async def test_list_validates_paging(
    client: AsyncClient, headers: dict[str, str], params: dict[str, int]
) -> None:
    response = await client.get(ORDERS_URL, params=params, headers=headers)
    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_list_needs_a_token(client: AsyncClient) -> None:
    response = await client.get(ORDERS_URL)
    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


@pytest.mark.parametrize(
    "role", [UserRole.MERCHANT_OWNER, UserRole.MERCHANT_STAFF, UserRole.COURIER, UserRole.ADMIN]
)
async def test_list_is_for_customers_only(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers, role: UserRole
) -> None:
    user = await user_factory(role=role)
    response = await client.get(ORDERS_URL, headers=auth_headers(user))
    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"


# ---------------------------------------------------------------------------
# GET /orders/{id}


async def test_detail_has_the_order_and_its_timeline(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    order: Order,
    headers: dict[str, str],
) -> None:
    await advance(db_session, parties, order.id, S.PREPARING)

    response = await client.get(order_url(order.id), headers=headers)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["id"] == str(order.id)
    assert body["status"] == "preparing"
    assert body["dispatch_status"] == "assigned"
    assert body["cancel_reason"] is None
    assert body["merchant_name"] == "Adama Burger House"
    assert body["delivery_address"]["latitude"] == pytest.approx(8.55)
    assert body["delivery_address"]["longitude"] == pytest.approx(39.27)
    assert body["delivery_address"]["address_text"] == "Bole road, house 12"
    assert body["total_santim"] == 30_500
    (item,) = body["items"]
    assert (item["product_name"], item["quantity"]) == ("Special burger", 2)
    assert [(h["from_status"], h["to_status"], h["actor_role"]) for h in body["history"]] == [
        (None, "pending_payment", "customer"),
        ("pending_payment", "payment_confirmed", "admin"),
        ("payment_confirmed", "accepted", "merchant"),
        ("accepted", "preparing", "merchant"),
    ]
    # Who exactly acted is not shown to the customer.
    assert "actor_user_id" not in body["history"][0]


async def test_detail_of_another_customers_order_is_not_found(
    client: AsyncClient, db_session: AsyncSession, headers: dict[str, str]
) -> None:
    stranger = await insert_parties(db_session)
    theirs = await insert_order(db_session, stranger.customer, stranger.merchant)
    response = await client.get(order_url(theirs.id), headers=headers)
    assert response.status_code == 404
    assert error_code(response) == "ORDER_NOT_FOUND"


async def test_detail_of_a_missing_order_is_not_found(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    response = await client.get(order_url(uuid7()), headers=headers)
    assert response.status_code == 404
    assert error_code(response) == "ORDER_NOT_FOUND"


async def test_detail_validates_the_id(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.get(order_url("not-a-uuid"), headers=headers)
    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_detail_needs_a_token(client: AsyncClient, order: Order) -> None:
    response = await client.get(order_url(order.id))
    assert response.status_code == 401


async def test_detail_is_for_customers_only(
    client: AsyncClient, parties: Parties, order: Order, auth_headers: Headers
) -> None:
    # Even the merchant of the order: merchants get their own endpoints.
    response = await client.get(order_url(order.id), headers=auth_headers(parties.owner))
    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"


async def test_checkout_orders_start_their_timeline_at_creation(
    app: FastAPI,
    client: AsyncClient,
    db_session: AsyncSession,
    redis: Redis,
    parties: Parties,
    headers: dict[str, str],
) -> None:
    """Checkout records the creation through the state machine."""
    app.dependency_overrides[utc_now] = lambda: WEDNESDAY_10_00  # the shop is open
    await insert_zone(db_session)
    _, product = await insert_shop(db_session, parties.owner, name="Checkout shop")
    address = await insert_address(db_session, parties.customer)
    await add_to_cart(client, headers, product)
    placed = await place_checkout(
        client, headers, await checkout_quote_id(client, headers, address)
    )
    assert placed.status_code == 201, placed.text
    order_id = placed.json()["orders"][0]["id"]

    response = await client.get(order_url(order_id), headers=headers)

    assert response.json()["history"] == [
        {
            "from_status": None,
            "to_status": "pending_payment",
            "actor_role": "customer",
            "reason": None,
            "created_at": response.json()["created_at"],
        }
    ]


# ---------------------------------------------------------------------------
# POST /orders/{id}/cancel


@pytest.mark.parametrize("status", [S.PENDING_PAYMENT, S.PAYMENT_CONFIRMED])
async def test_cancel_before_the_merchant_accepts(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    order: Order,
    headers: dict[str, str],
    status: OrderStatus,
) -> None:
    await advance(db_session, parties, order.id, status)

    response = await client.post(
        order_url(order.id, "cancel"), json={"reason": "  Ordered by mistake "}, headers=headers
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "cancelled"
    assert body["cancel_reason"] == "Ordered by mistake"
    last = body["history"][-1]
    assert (last["from_status"], last["to_status"], last["actor_role"]) == (
        status.value,
        "cancelled",
        "customer",
    )
    assert last["reason"] == "Ordered by mistake"
    history = await history_rows(db_session, order.id)
    assert history[-1].actor_user_id == parties.customer.id
    events = await event_rows(db_session, order.id)
    assert events[-1].payload["to_status"] == "cancelled"


@pytest.mark.parametrize(
    "status",
    [
        S.ACCEPTED,
        S.PREPARING,
        S.READY_FOR_PICKUP,
        S.COURIER_ASSIGNED,
        S.PICKED_UP,
        S.ON_THE_WAY,
        S.DELIVERED,
        S.CANCELLED,
        S.REJECTED,
        S.FAILED,
    ],
)
async def test_cancel_after_the_merchant_accepts_is_refused(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    order: Order,
    headers: dict[str, str],
    status: OrderStatus,
) -> None:
    await advance(db_session, parties, order.id, status)

    response = await _cancel(client, headers, order.id)

    assert response.status_code == 409
    assert error_code(response) == "INVALID_TRANSITION"
    assert response.json()["error"]["details"] == {
        "current_status": status.value,
        "requested_status": "cancelled",
        "allowed_next_statuses": [],
    }
    assert (await db_session.get_one(Order, order.id, populate_existing=True)).status == status


@pytest.mark.parametrize(
    "body",
    [{}, {"reason": ""}, {"reason": "   "}, {"reason": "x" * 501}, {"reason": "ok", "extra": 1}],
)
async def test_cancel_validates_the_reason(
    client: AsyncClient, order: Order, headers: dict[str, str], body: dict[str, object]
) -> None:
    response = await client.post(order_url(order.id, "cancel"), json=body, headers=headers)
    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_cancel_needs_a_token(client: AsyncClient, order: Order) -> None:
    response = await client.post(order_url(order.id, "cancel"), json={"reason": REASON})
    assert response.status_code == 401


@pytest.mark.parametrize("role", [ActorRole.MERCHANT, ActorRole.COURIER, ActorRole.ADMIN])
async def test_cancel_is_for_customers_only(
    client: AsyncClient, parties: Parties, order: Order, auth_headers: Headers, role: ActorRole
) -> None:
    user = {
        ActorRole.MERCHANT: parties.owner,
        ActorRole.COURIER: parties.courier_user,
        ActorRole.ADMIN: parties.admin,
    }[role]
    response = await _cancel(client, auth_headers(user), order.id)
    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"


async def test_cancel_another_customers_order_is_not_found(
    client: AsyncClient, db_session: AsyncSession, headers: dict[str, str]
) -> None:
    stranger = await insert_parties(db_session)
    theirs = await insert_order(db_session, stranger.customer, stranger.merchant)

    response = await _cancel(client, headers, theirs.id)

    assert response.status_code == 404
    assert error_code(response) == "ORDER_NOT_FOUND"
    assert (await db_session.get_one(Order, theirs.id)).status == S.PENDING_PAYMENT


async def test_cancel_a_missing_order_is_not_found(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    response = await _cancel(client, headers, uuid7())
    assert response.status_code == 404


async def test_cancel_asks_for_a_relay_once_committed(
    client: AsyncClient, order: Order, headers: dict[str, str], relay_requests: list[None]
) -> None:
    response = await _cancel(client, headers, order.id)
    assert response.status_code == 200
    assert len(relay_requests) == 1


async def test_refused_cancel_asks_for_no_relay(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    order: Order,
    headers: dict[str, str],
    relay_requests: list[None],
) -> None:
    await advance(db_session, parties, order.id, S.ACCEPTED)
    response = await _cancel(client, headers, order.id)
    assert response.status_code == 409
    assert relay_requests == []
