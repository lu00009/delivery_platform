"""POST /orders/{order_id}/reviews."""

import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.browse.router import utc_now
from app.modules.couriers.models import Courier
from app.modules.merchants.models import Merchant
from app.modules.orders.models import Order
from app.modules.payments.providers import FakeProvider
from app.modules.reviews.models import Review
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.ledger.helpers import Prices, deliver, insert_priced_order, pay
from tests.modules.orders.helpers import ORDERS_URL, Parties, error_code

Headers = Callable[[User], dict[str, str]]


def review_url(order_id: object) -> str:
    return f"{ORDERS_URL}/{order_id}/reviews"


@pytest.fixture
def clock(app: FastAPI) -> Iterator[list[datetime]]:
    """The request clock; append a time to move it."""
    times = [datetime.now(UTC)]
    app.dependency_overrides[utc_now] = lambda: times[-1]
    yield times
    app.dependency_overrides.pop(utc_now, None)


async def delivered(session: AsyncSession, parties: Parties, provider: FakeProvider) -> Order:
    order = await insert_priced_order(
        session, parties.customer, parties.merchant, Prices(), courier=parties.courier
    )
    await pay(session, provider, order.checkout_group_id)
    return await deliver(session, parties.owner, parties.courier_user, order.id)


@pytest.fixture
async def order(db_session: AsyncSession, parties: Parties, provider: FakeProvider) -> Order:
    return await delivered(db_session, parties, provider)


async def fresh[T](session: AsyncSession, model: type[T], row_id: uuid.UUID) -> T:
    row = await session.get(model, row_id, populate_existing=True)
    assert row is not None
    return row


async def post(
    client: AsyncClient, headers: dict[str, str], order_id: object, body: dict[str, Any]
) -> Any:
    return await client.post(review_url(order_id), json=body, headers=headers)


@pytest.mark.usefixtures("clock")
async def test_review_merchant_and_courier(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    order: Order,
    auth_headers: Headers,
) -> None:
    headers = auth_headers(parties.customer)

    merchant_review = await post(
        client, headers, order.id, {"target": "merchant", "rating": 4, "comment": " Tasty! "}
    )
    courier_review = await post(client, headers, order.id, {"target": "courier", "rating": 5})

    assert merchant_review.status_code == 201, merchant_review.text
    body = merchant_review.json()
    assert body["merchant_id"] == str(parties.merchant.id) and body["courier_id"] is None
    assert body["comment"] == "Tasty!"
    assert body["target_rating_avg"] == "4.00" and body["target_rating_count"] == 1
    assert courier_review.status_code == 201
    assert courier_review.json()["courier_id"] == str(parties.courier.id)

    merchant = await fresh(db_session, Merchant, parties.merchant.id)
    courier = await fresh(db_session, Courier, parties.courier.id)
    assert (merchant.rating_avg, merchant.rating_count) == (Decimal("4.00"), 1)
    assert (courier.rating_avg, courier.rating_count) == (Decimal("5.00"), 1)


@pytest.mark.usefixtures("clock")
async def test_rating_average_over_orders(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    provider: FakeProvider,
    auth_headers: Headers,
) -> None:
    headers = auth_headers(parties.customer)
    for rating in (5, 4, 4):
        order = await delivered(db_session, parties, provider)
        response = await post(client, headers, order.id, {"target": "merchant", "rating": rating})
        assert response.status_code == 201

    merchant = await fresh(db_session, Merchant, parties.merchant.id)
    assert (merchant.rating_avg, merchant.rating_count) == (Decimal("4.33"), 3)


@pytest.mark.usefixtures("clock")
async def test_one_review_per_order_and_target(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    order: Order,
    auth_headers: Headers,
) -> None:
    headers = auth_headers(parties.customer)
    await post(client, headers, order.id, {"target": "merchant", "rating": 2})

    again = await post(client, headers, order.id, {"target": "merchant", "rating": 5})

    assert again.status_code == 409
    assert error_code(again) == "REVIEW_ALREADY_EXISTS"
    merchant = await fresh(db_session, Merchant, parties.merchant.id)
    assert (merchant.rating_avg, merchant.rating_count) == (Decimal("2.00"), 1)


async def test_only_after_delivery(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    provider: FakeProvider,
    auth_headers: Headers,
) -> None:
    order = await insert_priced_order(
        db_session, parties.customer, parties.merchant, Prices(), courier=parties.courier
    )
    await pay(db_session, provider, order.checkout_group_id)

    response = await post(
        client, auth_headers(parties.customer), order.id, {"target": "merchant", "rating": 5}
    )

    assert response.status_code == 409
    assert error_code(response) == "ORDER_NOT_DELIVERED"
    assert response.json()["error"]["details"] == {"status": "payment_confirmed"}


async def test_within_seven_days_of_delivery(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    order: Order,
    auth_headers: Headers,
    clock: list[datetime],
) -> None:
    headers = auth_headers(parties.customer)
    clock.append(datetime.now(UTC) + timedelta(days=7, minutes=1))

    late = await post(client, headers, order.id, {"target": "merchant", "rating": 5})

    assert late.status_code == 409
    assert error_code(late) == "REVIEW_WINDOW_CLOSED"
    clock.append(datetime.now(UTC) + timedelta(days=6, hours=23))
    in_time = await post(client, headers, order.id, {"target": "merchant", "rating": 5})
    assert in_time.status_code == 201
    assert await db_session.scalar(select(Review.rating).where(Review.order_id == order.id)) == 5


@pytest.mark.parametrize(
    "body",
    [
        {"target": "merchant", "rating": 0},
        {"target": "merchant", "rating": 6},
        {"target": "merchant", "rating": 4, "comment": "x" * 501},
        {"target": "platform", "rating": 4},
        {"rating": 4},
        {"target": "merchant", "rating": 4, "extra": 1},
    ],
    ids=["rating-0", "rating-6", "comment-501", "bad-target", "no-target", "extra-field"],
)
async def test_validation(
    client: AsyncClient,
    parties: Parties,
    order: Order,
    auth_headers: Headers,
    body: dict[str, Any],
) -> None:
    response = await post(client, auth_headers(parties.customer), order.id, body)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_comment_of_500_characters_accepted(
    client: AsyncClient, parties: Parties, order: Order, auth_headers: Headers
) -> None:
    response = await post(
        client,
        auth_headers(parties.customer),
        order.id,
        {"target": "merchant", "rating": 3, "comment": "y" * 500},
    )

    assert response.status_code == 201


async def test_unauthorised(client: AsyncClient, order: Order) -> None:
    response = await client.post(review_url(order.id), json={"target": "merchant", "rating": 5})

    assert response.status_code == 401


async def test_forbidden_for_other_roles(
    client: AsyncClient, parties: Parties, order: Order, auth_headers: Headers
) -> None:
    for user in (parties.owner, parties.courier_user, parties.admin):
        response = await post(
            client, auth_headers(user), order.id, {"target": "merchant", "rating": 5}
        )
        assert response.status_code == 403, user.role


async def test_another_customers_order_not_found(
    client: AsyncClient, order: Order, user_factory: UserFactory, auth_headers: Headers
) -> None:
    stranger = await user_factory(role=UserRole.CUSTOMER)

    for order_id in (order.id, uuid.uuid4()):
        response = await post(
            client, auth_headers(stranger), order_id, {"target": "merchant", "rating": 5}
        )
        assert response.status_code == 404
        assert error_code(response) == "ORDER_NOT_FOUND"
