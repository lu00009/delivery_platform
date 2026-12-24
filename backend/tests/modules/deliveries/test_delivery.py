"""The assigned courier's delivery steps, the delivery code and issue reports."""

import uuid
from datetime import datetime

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.modules.browse.router import utc_now
from app.modules.deliveries import otp
from app.modules.deliveries.models import DeliveryIssue
from app.modules.dispatch.geo import CourierGeo
from app.modules.orders.models import Order, OrderStatus
from app.modules.uploads.models import UploadPurpose
from app.modules.users.models import UserRole
from tests.factories import UserFactory
from tests.modules.couriers.helpers import confirmed_upload
from tests.modules.dispatch.conftest import Headers
from tests.modules.dispatch.helpers import (
    accepted_order,
    add_courier,
    assign_through_offer,
    delivery_url,
    event_types,
    fresh_courier,
    fresh_order,
    put_on_shift,
    to_status,
)
from tests.modules.orders.helpers import Parties, error_code, history_rows, order_url

S = OrderStatus
STEPS = ["arrived-at-merchant", "picked-up", "arrived-at-customer", "deliver", "issue"]
WRONG = "0000"


@pytest.fixture(autouse=True)
def pinned_clock(app: FastAPI, now: datetime) -> None:
    app.dependency_overrides[utc_now] = lambda: now


@pytest.fixture
async def assigned(
    db_session: AsyncSession, parties: Parties, geo: CourierGeo, redis: Redis, now: datetime
) -> Order:
    """An accepted order the merchant is preparing, taken by ``parties.courier``."""
    order = await accepted_order(db_session, parties)
    await put_on_shift(db_session, geo, parties.courier, km=1, seen_at=now)
    return await assign_through_offer(
        db_session, geo, order.id, parties.courier, parties.courier_user, now
    )


@pytest.fixture
def courier_headers(parties: Parties, auth_headers: Headers) -> dict[str, str]:
    return auth_headers(parties.courier_user)


@pytest.fixture
def customer_headers(parties: Parties, auth_headers: Headers) -> dict[str, str]:
    return auth_headers(parties.customer)


async def _pick_up(
    client: AsyncClient,
    session: AsyncSession,
    parties: Parties,
    order: Order,
    headers: dict[str, str],
    customer_headers: dict[str, str],
) -> str:
    """Ready the order, pick it up and return the code the customer sees."""
    await to_status(session, parties, order.id, S.READY_FOR_PICKUP)
    response = await client.post(delivery_url(order.id, "picked-up"), headers=headers)
    assert response.status_code == 200, response.text
    detail = await client.get(order_url(order.id), headers=customer_headers)
    code: str = detail.json()["delivery_otp"]
    return code


def _body(step: str) -> dict[str, str] | None:
    return {"deliver": {"otp": WRONG}, "issue": {"type": "OTHER", "note": "x"}}.get(step)


# ---------------------------------------------------------------------------
# Arrived at merchant


async def test_arrived_at_merchant(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Order,
    courier_headers: dict[str, str],
    now: datetime,
) -> None:
    response = await client.post(
        delivery_url(assigned.id, "arrived-at-merchant"), headers=courier_headers
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["arrived_at_merchant_at"] is not None
    assert body["status"] == "accepted"
    assert body["merchant"]["name"]
    assert body["items"][0] == {
        "product_name": "Special burger",
        "icon_key": "burger",
        "quantity": 2,
        "options": [],
        "note": None,
    }
    assert (await fresh_order(db_session, assigned.id)).courier_arrived_merchant_at == now
    assert (await event_types(db_session, assigned.id))[-1] == "order.courier_arrived"


async def test_arrived_at_merchant_twice_keeps_the_first_time(
    client: AsyncClient,
    app: FastAPI,
    db_session: AsyncSession,
    assigned: Order,
    courier_headers: dict[str, str],
    now: datetime,
) -> None:
    url = delivery_url(assigned.id, "arrived-at-merchant")
    assert (await client.post(url, headers=courier_headers)).status_code == 200
    app.dependency_overrides[utc_now] = lambda: now.replace(year=now.year + 1)

    response = await client.post(url, headers=courier_headers)

    assert response.status_code == 200, response.text
    assert (await fresh_order(db_session, assigned.id)).courier_arrived_merchant_at == now


# ---------------------------------------------------------------------------
# Picked up


async def test_picked_up_moves_the_order_on_its_way_and_issues_the_code(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    assigned: Order,
    courier_headers: dict[str, str],
    customer_headers: dict[str, str],
    settings: Settings,
) -> None:
    await to_status(db_session, parties, assigned.id, S.READY_FOR_PICKUP)

    response = await client.post(delivery_url(assigned.id, "picked-up"), headers=courier_headers)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "on_the_way"
    assert body["customer_phone"] == parties.customer.phone
    assert body["otp_attempts_left"] == 5
    moves = [(h.from_status, h.to_status) for h in await history_rows(db_session, assigned.id)]
    assert moves[-2:] == [(S.READY_FOR_PICKUP, S.PICKED_UP), (S.PICKED_UP, S.ON_THE_WAY)]

    detail = await client.get(order_url(assigned.id), headers=customer_headers)
    code = detail.json()["delivery_otp"]
    assert len(code) == 4 and code.isdigit()
    order = await fresh_order(db_session, assigned.id)
    # Only the hash is stored on the order, never the code.
    assert order.delivery_otp_hash == otp.hash_code(settings, order.id, code)
    assert code not in str(order.delivery_otp_hash)


async def test_the_customer_sees_no_code_before_pickup(
    client: AsyncClient, assigned: Order, customer_headers: dict[str, str]
) -> None:
    detail = await client.get(order_url(assigned.id), headers=customer_headers)

    assert detail.status_code == 200, detail.text
    assert detail.json()["delivery_otp"] is None


@pytest.mark.parametrize("status", [S.ACCEPTED, S.PREPARING])
async def test_picked_up_before_the_order_is_ready_is_refused(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    assigned: Order,
    courier_headers: dict[str, str],
    status: OrderStatus,
) -> None:
    if status == S.PREPARING:
        await to_status(db_session, parties, assigned.id, S.PREPARING)

    response = await client.post(delivery_url(assigned.id, "picked-up"), headers=courier_headers)

    assert response.status_code == 409
    assert error_code(response) == "ORDER_NOT_READY"
    assert (await fresh_order(db_session, assigned.id)).status == status


async def test_arrived_at_merchant_after_pickup_is_refused(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    assigned: Order,
    courier_headers: dict[str, str],
    customer_headers: dict[str, str],
) -> None:
    await _pick_up(client, db_session, parties, assigned, courier_headers, customer_headers)

    response = await client.post(
        delivery_url(assigned.id, "arrived-at-merchant"), headers=courier_headers
    )

    assert response.status_code == 409
    assert error_code(response) == "INVALID_DELIVERY_STEP"
    assert response.json()["error"]["details"]["current_status"] == "on_the_way"


# ---------------------------------------------------------------------------
# Arrived at customer


async def test_arrived_at_customer(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    assigned: Order,
    courier_headers: dict[str, str],
    now: datetime,
    customer_headers: dict[str, str],
) -> None:
    await _pick_up(client, db_session, parties, assigned, courier_headers, customer_headers)

    response = await client.post(
        delivery_url(assigned.id, "arrived-at-customer"), headers=courier_headers
    )

    assert response.status_code == 200, response.text
    assert (await fresh_order(db_session, assigned.id)).courier_arrived_customer_at == now


async def test_arrived_at_customer_before_pickup_is_refused(
    client: AsyncClient, assigned: Order, courier_headers: dict[str, str]
) -> None:
    response = await client.post(
        delivery_url(assigned.id, "arrived-at-customer"), headers=courier_headers
    )

    assert response.status_code == 409
    assert error_code(response) == "INVALID_DELIVERY_STEP"


# ---------------------------------------------------------------------------
# Deliver


async def test_deliver_with_the_right_code(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    assigned: Order,
    courier_headers: dict[str, str],
    customer_headers: dict[str, str],
) -> None:
    code = await _pick_up(client, db_session, parties, assigned, courier_headers, customer_headers)

    response = await client.post(
        delivery_url(assigned.id, "deliver"), json={"otp": code}, headers=courier_headers
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "delivered"
    assert (await fresh_courier(db_session, parties.courier.id)).current_order_count == 0
    detail = await client.get(order_url(assigned.id), headers=customer_headers)
    assert detail.json()["delivery_otp"] is None


async def test_a_wrong_code_is_counted(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    assigned: Order,
    courier_headers: dict[str, str],
    customer_headers: dict[str, str],
) -> None:
    await _pick_up(client, db_session, parties, assigned, courier_headers, customer_headers)

    response = await client.post(
        delivery_url(assigned.id, "deliver"), json={"otp": WRONG}, headers=courier_headers
    )

    assert response.status_code == 422
    assert error_code(response) == "INVALID_DELIVERY_OTP"
    assert response.json()["error"]["details"] == {"attempts_left": 4}
    order = await fresh_order(db_session, assigned.id)
    # Committed even though the request failed.
    assert (order.status, order.delivery_otp_attempts) == (S.ON_THE_WAY, 1)


async def test_five_wrong_codes_lock_the_delivery(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    assigned: Order,
    courier_headers: dict[str, str],
    now: datetime,
    customer_headers: dict[str, str],
) -> None:
    code = await _pick_up(client, db_session, parties, assigned, courier_headers, customer_headers)
    wrong = "1111" if code != "1111" else "2222"
    url = delivery_url(assigned.id, "deliver")

    answers = [
        await client.post(url, json={"otp": wrong}, headers=courier_headers) for _ in range(5)
    ]

    assert [r.status_code for r in answers] == [422, 422, 422, 422, 409]
    assert [r.json()["error"]["details"].get("attempts_left") for r in answers[:4]] == [
        4,
        3,
        2,
        1,
    ]
    assert error_code(answers[4]) == "DELIVERY_OTP_LOCKED"
    order = await fresh_order(db_session, assigned.id)
    assert order.delivery_otp_attempts == 5
    assert (order.needs_attention, order.needs_attention_reason) == (True, "DELIVERY_OTP_LOCKED")
    assert order.needs_attention_at == now
    assert "order.needs_attention" in await event_types(db_session, assigned.id)

    # Locked: even the right code is refused now; the courier must contact support.
    response = await client.post(url, json={"otp": code}, headers=courier_headers)

    assert response.status_code == 409
    assert error_code(response) == "DELIVERY_OTP_LOCKED"
    assert (await fresh_order(db_session, assigned.id)).status == S.ON_THE_WAY


async def test_deliver_before_pickup_is_refused(
    client: AsyncClient, assigned: Order, courier_headers: dict[str, str]
) -> None:
    response = await client.post(
        delivery_url(assigned.id, "deliver"), json={"otp": WRONG}, headers=courier_headers
    )

    assert response.status_code == 409
    assert error_code(response) == "INVALID_DELIVERY_STEP"


@pytest.mark.parametrize("body", [{}, {"otp": "123"}, {"otp": "12345"}, {"otp": "12a4"}])
async def test_deliver_validation(
    client: AsyncClient,
    assigned: Order,
    courier_headers: dict[str, str],
    body: dict[str, object],
) -> None:
    response = await client.post(
        delivery_url(assigned.id, "deliver"), json=body, headers=courier_headers
    )

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


# ---------------------------------------------------------------------------
# Issues


async def test_report_an_issue(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    assigned: Order,
    courier_headers: dict[str, str],
    now: datetime,
) -> None:
    photo = await confirmed_upload(
        db_session, parties.courier_user, purpose=UploadPurpose.DELIVERY_ISSUE_PHOTO
    )

    response = await client.post(
        delivery_url(assigned.id, "issue"),
        json={"type": "MERCHANT_NOT_READY", "note": "Shop closed", "photo_key": photo},
        headers=courier_headers,
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert (body["type"], body["note"], body["photo_key"]) == (
        "MERCHANT_NOT_READY",
        "Shop closed",
        photo,
    )
    [issue] = await db_session.scalars(
        select(DeliveryIssue).where(DeliveryIssue.order_id == assigned.id)
    )
    assert issue.courier_id == parties.courier.id
    order = await fresh_order(db_session, assigned.id)
    assert (order.needs_attention, order.needs_attention_reason) == (True, "MERCHANT_NOT_READY")
    assert order.status == S.ACCEPTED


async def test_issue_photo_must_be_a_confirmed_upload_of_the_courier(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    assigned: Order,
    courier_headers: dict[str, str],
) -> None:
    others = await confirmed_upload(
        db_session, parties.customer, purpose=UploadPurpose.DELIVERY_ISSUE_PHOTO
    )

    response = await client.post(
        delivery_url(assigned.id, "issue"),
        json={"type": "WRONG_LOCATION", "photo_key": others},
        headers=courier_headers,
    )

    assert response.status_code == 404
    assert error_code(response) == "UPLOAD_NOT_FOUND"
    assert not (await fresh_order(db_session, assigned.id)).needs_attention


@pytest.mark.parametrize(
    "body",
    [{}, {"type": "OTHER"}, {"type": "LOST"}, {"type": "WRONG_LOCATION", "x": 1}],
)
async def test_issue_validation(
    client: AsyncClient,
    assigned: Order,
    courier_headers: dict[str, str],
    body: dict[str, object],
) -> None:
    response = await client.post(
        delivery_url(assigned.id, "issue"), json=body, headers=courier_headers
    )

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_issue_on_a_delivered_order_is_refused(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    assigned: Order,
    courier_headers: dict[str, str],
    customer_headers: dict[str, str],
) -> None:
    code = await _pick_up(client, db_session, parties, assigned, courier_headers, customer_headers)
    await client.post(
        delivery_url(assigned.id, "deliver"), json={"otp": code}, headers=courier_headers
    )

    response = await client.post(
        delivery_url(assigned.id, "issue"),
        json={"type": "CUSTOMER_UNREACHABLE"},
        headers=courier_headers,
    )

    assert response.status_code == 409
    assert error_code(response) == "INVALID_DELIVERY_STEP"


# ---------------------------------------------------------------------------
# Who may act


@pytest.mark.parametrize("step", STEPS)
async def test_another_courier_gets_404(
    client: AsyncClient,
    db_session: AsyncSession,
    geo: CourierGeo,
    assigned: Order,
    auth_headers: Headers,
    now: datetime,
    step: str,
) -> None:
    other_user, _ = await add_courier(db_session, geo, km=3, seen_at=now)

    response = await client.post(
        delivery_url(assigned.id, step),
        json=_body(step),
        headers=auth_headers(other_user),
    )

    assert response.status_code == 404
    assert error_code(response) == "ORDER_NOT_FOUND"


@pytest.mark.parametrize("step", ["arrived-at-merchant", "picked-up", "arrived-at-customer"])
async def test_missing_order_is_404(
    client: AsyncClient, parties: Parties, courier_headers: dict[str, str], step: str
) -> None:
    response = await client.post(delivery_url(uuid.uuid4(), step), headers=courier_headers)

    assert response.status_code == 404
    assert error_code(response) == "ORDER_NOT_FOUND"


@pytest.mark.parametrize("step", STEPS)
async def test_steps_need_authentication(client: AsyncClient, step: str) -> None:
    response = await client.post(delivery_url(uuid.uuid4(), step), json={})

    assert response.status_code == 401


@pytest.mark.parametrize("step", STEPS)
@pytest.mark.parametrize("role", [UserRole.CUSTOMER, UserRole.MERCHANT_OWNER, UserRole.ADMIN])
async def test_steps_are_for_couriers_only(
    client: AsyncClient,
    user_factory: UserFactory,
    assigned: Order,
    auth_headers: Headers,
    step: str,
    role: UserRole,
) -> None:
    response = await client.post(
        delivery_url(assigned.id, step),
        json=_body(step),
        headers=auth_headers(await user_factory(role=role)),
    )

    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"
