"""POST /payments/initiate and GET /payments/{id}/status."""

import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
import respx
from httpx import AsyncClient, Response
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.ids import uuid7
from app.modules.orders import state_machine
from app.modules.orders.models import OrderStatus
from app.modules.payments.models import Payment, PaymentStatus
from app.modules.payments.providers import ChapaProvider
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.orders.helpers import REASON, Parties, insert_parties
from tests.modules.payments.helpers import (
    CHAPA_BASE,
    GROUP_TOTAL,
    INITIATE_URL,
    Checkout,
    error_code,
    insert_checkout,
    status_url,
)

Headers = Callable[[User], dict[str, str]]


def _key() -> dict[str, str]:
    return {"Idempotency-Key": uuid7().hex}


async def _initiate(
    client: AsyncClient, checkout: Checkout, headers: dict[str, str], key: str | None = None
) -> Response:
    return await client.post(
        INITIATE_URL,
        json={"checkout_group_id": str(checkout.group.id)},
        headers={**headers, "Idempotency-Key": key or uuid7().hex},
    )


async def _payment_count(session: AsyncSession) -> int:
    return int(await session.scalar(select(func.count()).select_from(Payment)) or 0)


async def test_initiate_returns_a_checkout_url(
    client: AsyncClient, db_session: AsyncSession, checkout: Checkout, headers: dict[str, str]
) -> None:
    response = await client.post(
        INITIATE_URL,
        json={"checkout_group_id": str(checkout.group.id)},
        headers={**headers, **_key()},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["provider"] == "fake"
    assert body["status"] == "initiated"
    assert body["amount_santim"] == GROUP_TOTAL
    assert body["currency"] == "ETB"
    assert re.fullmatch(r"DP-[0-9A-Z]{17}", body["tx_ref"])
    assert body["checkout_url"] == f"http://api.test/api/v1/payments/fake/{body['tx_ref']}"
    payment = await db_session.get_one(Payment, body["payment_id"])
    assert payment.checkout_group_id == checkout.group.id


@pytest.mark.parametrize(
    ("extra", "return_url"),
    [
        ({}, "https://app.test/payments/return"),
        ({"return_to": "web"}, "https://app.test/payments/return"),
        ({"return_to": "app"}, None),
    ],
)
@respx.mock
async def test_initiate_tells_the_provider_where_to_return(
    client: AsyncClient,
    use_chapa: ChapaProvider,
    checkout: Checkout,
    headers: dict[str, str],
    extra: dict[str, str],
    return_url: str | None,
) -> None:
    route = respx.post(f"{CHAPA_BASE}/payments/hosted").respond(
        200, json={"status": "success", "data": {"checkout_url": "https://chapa.test/x"}}
    )

    response = await client.post(
        INITIATE_URL,
        json={"checkout_group_id": str(checkout.group.id), **extra},
        headers={**headers, **_key()},
    )

    assert response.status_code == 200, response.text
    sent = json.loads(route.calls.last.request.content)
    assert sent.get("return_url") == return_url


async def test_initiate_refuses_an_unknown_return_target(
    client: AsyncClient, checkout: Checkout, headers: dict[str, str]
) -> None:
    response = await client.post(
        INITIATE_URL,
        json={"checkout_group_id": str(checkout.group.id), "return_to": "https://evil.example"},
        headers={**headers, **_key()},
    )

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_initiate_reuses_the_open_payment(
    client: AsyncClient, db_session: AsyncSession, checkout: Checkout, headers: dict[str, str]
) -> None:
    first = await client.post(
        INITIATE_URL,
        json={"checkout_group_id": str(checkout.group.id)},
        headers={**headers, **_key()},
    )
    second = await client.post(
        INITIATE_URL,
        json={"checkout_group_id": str(checkout.group.id)},
        headers={**headers, **_key()},
    )

    assert second.status_code == 200
    assert second.json() == first.json()
    assert await _payment_count(db_session) == 1


async def test_initiate_replays_the_same_idempotency_key(
    client: AsyncClient, checkout: Checkout, headers: dict[str, str]
) -> None:
    key = _key()
    body = {"checkout_group_id": str(checkout.group.id)}
    first = await client.post(INITIATE_URL, json=body, headers={**headers, **key})
    replay = await client.post(INITIATE_URL, json=body, headers={**headers, **key})
    assert replay.json() == first.json()


async def test_initiate_requires_an_idempotency_key(
    client: AsyncClient, checkout: Checkout, headers: dict[str, str]
) -> None:
    response = await client.post(
        INITIATE_URL, json={"checkout_group_id": str(checkout.group.id)}, headers=headers
    )
    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


@pytest.mark.parametrize(
    "body", [{}, {"checkout_group_id": "nope"}, {"checkout_group_id": None}, {"amount": 1}]
)
async def test_initiate_validates_the_body(
    client: AsyncClient, headers: dict[str, str], body: dict[str, object]
) -> None:
    response = await client.post(INITIATE_URL, json=body, headers={**headers, **_key()})
    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_initiate_needs_a_token(client: AsyncClient, checkout: Checkout) -> None:
    response = await client.post(
        INITIATE_URL, json={"checkout_group_id": str(checkout.group.id)}, headers=_key()
    )
    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


@pytest.mark.parametrize(
    "role", [UserRole.MERCHANT_OWNER, UserRole.MERCHANT_STAFF, UserRole.COURIER, UserRole.ADMIN]
)
async def test_initiate_is_for_customers_only(
    client: AsyncClient,
    checkout: Checkout,
    user_factory: UserFactory,
    auth_headers: Headers,
    role: UserRole,
) -> None:
    user = await user_factory(role=role)
    response = await _initiate(client, checkout, auth_headers(user))
    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"


async def test_initiate_another_customers_checkout_is_not_found(
    client: AsyncClient, db_session: AsyncSession, headers: dict[str, str]
) -> None:
    stranger = await insert_parties(db_session)
    theirs = await insert_checkout(db_session, stranger.customer, stranger.merchant)
    response = await _initiate(client, theirs, headers)
    assert response.status_code == 404
    assert error_code(response) == "CHECKOUT_GROUP_NOT_FOUND"


async def test_initiate_unknown_checkout_is_not_found(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    response = await client.post(
        INITIATE_URL, json={"checkout_group_id": str(uuid7())}, headers={**headers, **_key()}
    )
    assert response.status_code == 404
    assert error_code(response) == "CHECKOUT_GROUP_NOT_FOUND"


async def test_initiate_refuses_when_an_order_is_no_longer_pending_payment(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    checkout: Checkout,
    headers: dict[str, str],
) -> None:
    await state_machine.transition(
        db_session,
        checkout.orders[0].id,
        OrderStatus.CANCELLED,
        parties.actor(state_machine.CUSTOMER),
        reason=REASON,
    )
    response = await _initiate(client, checkout, headers)
    assert response.status_code == 409
    assert error_code(response) == "ORDERS_NOT_PAYABLE"
    assert await _payment_count(db_session) == 0


@respx.mock
async def test_initiate_with_chapa_stores_nothing_when_chapa_fails(
    client: AsyncClient,
    db_session: AsyncSession,
    checkout: Checkout,
    headers: dict[str, str],
    use_chapa: ChapaProvider,
) -> None:
    respx.post(f"{CHAPA_BASE}/payments/hosted").respond(500)
    response = await _initiate(client, checkout, headers)
    assert response.status_code == 502
    assert error_code(response) == "PAYMENT_PROVIDER_ERROR"
    assert await _payment_count(db_session) == 0


@respx.mock
async def test_initiate_with_chapa_returns_chapas_checkout_url(
    client: AsyncClient, checkout: Checkout, headers: dict[str, str], use_chapa: ChapaProvider
) -> None:
    respx.post(f"{CHAPA_BASE}/payments/hosted").respond(
        200,
        json={"status": "success", "data": {"checkout_url": "https://checkout.chapa.global/CHabc"}},
    )
    response = await _initiate(client, checkout, headers)
    assert response.status_code == 200
    body = response.json()
    assert (body["provider"], body["checkout_url"]) == (
        "chapa",
        "https://checkout.chapa.global/CHabc",
    )


# ---------------------------------------------------------------------------
# GET /payments/{id}/status


async def test_status_is_read_only_and_not_final_while_open(
    client: AsyncClient, payment: Payment, headers: dict[str, str]
) -> None:
    response = await client.get(status_url(payment.id), headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "initiated"
    assert body["is_final"] is False
    assert body["paid_at"] is None
    assert body["amount_santim"] == GROUP_TOTAL


async def test_polling_an_open_payment_asks_the_provider_at_most_every_few_seconds(
    client: AsyncClient,
    payment: Payment,
    headers: dict[str, str],
    redis: Redis,
    queued: list[tuple[str, tuple[Any, ...]]],
) -> None:
    queued.clear()
    for _ in range(3):
        assert (await client.get(status_url(payment.id), headers=headers)).status_code == 200

    assert queued == [("payments.verify_payment", (str(payment.id),))]
    assert 0 < await redis.ttl(f"payments:verify:{payment.id}") <= 5


async def test_polling_a_finished_payment_asks_nobody(
    client: AsyncClient,
    db_session: AsyncSession,
    payment: Payment,
    headers: dict[str, str],
    queued: list[tuple[str, tuple[Any, ...]]],
) -> None:
    payment.status = PaymentStatus.SUCCEEDED
    payment.paid_at = datetime.now(UTC)
    await db_session.flush()
    queued.clear()

    response = await client.get(status_url(payment.id), headers=headers)

    assert response.json()["is_final"] is True
    assert queued == []


async def test_status_of_another_customers_payment_is_not_found(
    client: AsyncClient,
    payment: Payment,
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    other = await user_factory(role=UserRole.CUSTOMER)
    response = await client.get(status_url(payment.id), headers=auth_headers(other))
    assert response.status_code == 404
    assert error_code(response) == "PAYMENT_NOT_FOUND"


async def test_status_needs_a_token(client: AsyncClient, payment: Payment) -> None:
    response = await client.get(status_url(payment.id))
    assert response.status_code == 401


async def test_status_is_for_customers_only(
    client: AsyncClient, payment: Payment, parties: Parties, auth_headers: Headers
) -> None:
    response = await client.get(status_url(payment.id), headers=auth_headers(parties.owner))
    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"


async def test_status_validates_the_id(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.get(status_url("not-a-uuid"), headers=headers)
    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"
