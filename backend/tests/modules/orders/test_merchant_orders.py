"""Merchant order endpoints: views, accept / reject / preparing / ready, and the accept timeout.

Every order here belongs to a paid checkout (``insert_checkout`` from the
payments tests: two orders of one tracked-stock product) whose orders are
``payment_confirmed``.
"""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.phone import mask_phone
from app.modules.browse.service import LOCAL_TIMEZONE
from app.modules.merchants.models import Merchant, MerchantStaff, MerchantStaffRole, MerchantStatus
from app.modules.orders import service
from app.modules.orders.accept_timeout import ACCEPT_TIMEOUT_TASK
from app.modules.orders.models import ActorRole, Order, OrderStatus
from app.modules.payments.models import Payment, PaymentStatus, Refund, RefundStatus
from app.modules.payments.providers import FakeProvider
from app.modules.payments.router import get_payment_provider
from app.modules.platform_settings.models import DEFAULT_VALUES
from app.modules.users.models import User, UserRole
from tests.conftest import SentTask
from tests.factories import UserFactory
from tests.modules.catalog.helpers import insert_merchant
from tests.modules.orders.helpers import (
    MERCHANT_ORDERS_URL,
    STORE_URL,
    Parties,
    advance,
    confirm_paid,
    error_code,
    event_rows,
    history_rows,
    insert_order,
    insert_parties,
    insert_succeeded_payment,
    merchant_order_url,
)
from tests.modules.payments.helpers import QUANTITY, STOCK_LEFT, Checkout, fresh, insert_checkout

S = OrderStatus
Headers = Callable[[User], dict[str, str]]
ACCEPT = {"prep_minutes": 25}
REJECT = {"reason_code": "OUT_OF_STOCK"}


@pytest.fixture
def fake(redis: Redis) -> FakeProvider:
    return FakeProvider(redis, "http://api.test")


@pytest.fixture(autouse=True)
def wire_provider(app: FastAPI, fake: FakeProvider) -> None:
    app.dependency_overrides[get_payment_provider] = lambda: fake


@pytest.fixture
async def parties(db_session: AsyncSession) -> Parties:
    return await insert_parties(db_session)


@pytest.fixture
async def paid(db_session: AsyncSession, parties: Parties) -> Checkout:
    """A paid checkout of two ``payment_confirmed`` orders at ``parties.merchant``."""
    checkout = await insert_checkout(db_session, parties.customer, parties.merchant)
    await insert_succeeded_payment(db_session, checkout.group.id)
    await confirm_paid(db_session, [o.id for o in checkout.orders])
    return checkout


@pytest.fixture
def order(paid: Checkout) -> Order:
    return paid.orders[0]


@pytest.fixture
def owner_headers(parties: Parties, auth_headers: Headers) -> dict[str, str]:
    return auth_headers(parties.owner)


@pytest.fixture
async def rival(db_session: AsyncSession, user_factory: UserFactory) -> User:
    """The owner of another merchant (merchant B), with nothing to do with ``parties.merchant``."""
    owner = await user_factory(role=UserRole.MERCHANT_OWNER)
    await insert_merchant(db_session, owner, name="Rival Pizza")
    return owner


async def _add_staff(session: AsyncSession, merchant: Merchant, user: User) -> None:
    session.add(
        MerchantStaff(merchant_id=merchant.id, user_id=user.id, role=MerchantStaffRole.STAFF)
    )
    await session.flush()


async def _refunds(session: AsyncSession, order_id: uuid.UUID) -> list[Refund]:
    result = await session.scalars(
        select(Refund)
        .where(Refund.order_id == order_id)
        .order_by(Refund.id)
        .execution_options(populate_existing=True)
    )
    return list(result)


async def _status(session: AsyncSession, order_id: uuid.UUID) -> OrderStatus:
    status = await session.scalar(
        select(Order.status).where(Order.id == order_id).execution_options(populate_existing=True)
    )
    assert status is not None
    return status


# ---------------------------------------------------------------------------
# Who may call


ENDPOINTS = [
    ("get", "", None),
    ("post", "accept", ACCEPT),
    ("post", "reject", REJECT),
    ("post", "preparing", None),
    ("post", "ready", None),
]


async def test_endpoints_need_a_token(client: AsyncClient, order: Order) -> None:
    assert (await client.get(MERCHANT_ORDERS_URL)).status_code == 401
    for method, action, body in ENDPOINTS:
        response = await client.request(method, merchant_order_url(order.id, action), json=body)
        assert response.status_code == 401, action
    for action in ("open", "close"):
        assert (await client.post(f"{STORE_URL}/{action}")).status_code == 401


@pytest.mark.parametrize("role", [UserRole.CUSTOMER, UserRole.COURIER, UserRole.ADMIN])
async def test_other_roles_are_forbidden(
    client: AsyncClient,
    order: Order,
    user_factory: UserFactory,
    auth_headers: Headers,
    role: UserRole,
) -> None:
    headers = auth_headers(await user_factory(role=role))
    response = await client.get(MERCHANT_ORDERS_URL, headers=headers)
    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"
    for method, action, body in ENDPOINTS:
        response = await client.request(
            method, merchant_order_url(order.id, action), json=body, headers=headers
        )
        assert response.status_code == 403, action
    for action in ("open", "close"):
        assert (await client.post(f"{STORE_URL}/{action}", headers=headers)).status_code == 403


async def test_staff_of_merchant_b_cannot_see_or_touch_merchant_a_orders(
    client: AsyncClient,
    db_session: AsyncSession,
    order: Order,
    rival: User,
    auth_headers: Headers,
) -> None:
    headers = auth_headers(rival)

    listed = await client.get(MERCHANT_ORDERS_URL, headers=headers)
    assert listed.status_code == 200
    assert listed.json()["items"] == []

    for method, action, body in ENDPOINTS:
        response = await client.request(
            method, merchant_order_url(order.id, action), json=body, headers=headers
        )
        assert response.status_code == 404, action
        assert error_code(response) == "ORDER_NOT_FOUND"

    assert await _status(db_session, order.id) == S.PAYMENT_CONFIRMED
    assert await _refunds(db_session, order.id) == []


async def test_rival_cannot_pick_merchant_a_by_id(
    client: AsyncClient, parties: Parties, rival: User, auth_headers: Headers
) -> None:
    params = {"merchant_id": str(parties.merchant.id)}
    response = await client.get(MERCHANT_ORDERS_URL, params=params, headers=auth_headers(rival))
    assert response.status_code == 404
    assert error_code(response) == "MERCHANT_NOT_FOUND"
    response = await client.post(f"{STORE_URL}/close", params=params, headers=auth_headers(rival))
    assert response.status_code == 404
    assert error_code(response) == "MERCHANT_NOT_FOUND"


async def test_staff_member_can_work_the_order(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    order: Order,
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    staff = await user_factory(role=UserRole.MERCHANT_STAFF)
    await _add_staff(db_session, parties.merchant, staff)

    response = await client.post(
        merchant_order_url(order.id, "accept"), json=ACCEPT, headers=auth_headers(staff)
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "accepted"
    history = await history_rows(db_session, order.id)
    assert history[-1].actor_role == ActorRole.MERCHANT
    assert history[-1].actor_user_id == staff.id


async def test_staff_without_a_merchant_gets_404(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers
) -> None:
    headers = auth_headers(await user_factory(role=UserRole.MERCHANT_STAFF))
    response = await client.get(MERCHANT_ORDERS_URL, headers=headers)
    assert response.status_code == 404
    assert error_code(response) == "MERCHANT_NOT_FOUND"


# ---------------------------------------------------------------------------
# Listing


async def test_list_shows_paid_orders_only_newest_first(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    paid: Checkout,
    owner_headers: dict[str, str],
) -> None:
    unpaid = await insert_order(db_session, parties.customer, parties.merchant)
    # Paid, then cancelled by the customer: still in the merchant's list.
    cancelled = await insert_order(db_session, parties.customer, parties.merchant)
    await advance(db_session, parties, cancelled.id, S.PAYMENT_CONFIRMED)
    await advance(db_session, parties, cancelled.id, S.CANCELLED)

    response = await client.get(MERCHANT_ORDERS_URL, headers=owner_headers)

    assert response.status_code == 200, response.text
    items = response.json()["items"]
    ids = [item["id"] for item in items]
    assert str(unpaid.id) not in ids
    # One transaction: created_at ties, so ids (UUIDv7, time-ordered) decide.
    expected = sorted([*(o.id for o in paid.orders), cancelled.id], reverse=True)
    assert ids == [str(i) for i in expected]
    first = next(i for i in items if i["id"] == str(paid.orders[0].id))
    assert first["status"] == "payment_confirmed"
    assert first["item_count"] == QUANTITY
    assert first["total_santim"] == paid.orders[0].total_santim
    assert first["accepted_at"] is None
    assert "customer_phone" not in str(items)


async def test_list_filters_by_status(
    client: AsyncClient, paid: Checkout, owner_headers: dict[str, str]
) -> None:
    accept = await client.post(
        merchant_order_url(paid.orders[0].id, "accept"), json=ACCEPT, headers=owner_headers
    )
    assert accept.status_code == 200

    response = await client.get(
        MERCHANT_ORDERS_URL, params={"status": "accepted"}, headers=owner_headers
    )

    assert [i["id"] for i in response.json()["items"]] == [str(paid.orders[0].id)]
    assert response.json()["items"][0]["accepted_at"] is not None


async def test_list_filters_by_local_day(
    client: AsyncClient, order: Order, owner_headers: dict[str, str]
) -> None:
    placed_on = order.created_at.astimezone(LOCAL_TIMEZONE).date()

    same_day = await client.get(
        MERCHANT_ORDERS_URL, params={"date": placed_on.isoformat()}, headers=owner_headers
    )
    next_day = await client.get(
        MERCHANT_ORDERS_URL,
        params={"date": (placed_on + timedelta(days=1)).isoformat()},
        headers=owner_headers,
    )

    assert str(order.id) in [i["id"] for i in same_day.json()["items"]]
    assert next_day.json()["items"] == []


def test_local_day_is_addis_ababa_midnight_to_midnight() -> None:
    start, end = service._local_day_utc(datetime(2026, 12, 13).date())
    # UTC+3: the local day starts at 21:00 UTC the evening before.
    assert start.astimezone(UTC) == datetime(2026, 12, 12, 21, 0, tzinfo=UTC)
    assert end - start == timedelta(days=1)


@pytest.mark.parametrize(
    "params", [{"status": "eaten"}, {"date": "13-12-2026"}, {"merchant_id": "nope"}]
)
async def test_list_validation_errors(
    client: AsyncClient, owner_headers: dict[str, str], parties: Parties, params: dict[str, str]
) -> None:
    response = await client.get(MERCHANT_ORDERS_URL, params=params, headers=owner_headers)
    assert response.status_code == 422


async def test_owner_of_several_merchants_must_name_one(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    order: Order,
    owner_headers: dict[str, str],
) -> None:
    second = await insert_merchant(db_session, parties.owner, name="Second Branch")

    response = await client.get(MERCHANT_ORDERS_URL, headers=owner_headers)
    assert response.status_code == 422
    assert error_code(response) == "MERCHANT_ID_REQUIRED"
    assert set(response.json()["error"]["details"]["merchant_ids"]) == {
        str(parties.merchant.id),
        str(second.id),
    }

    first = await client.get(
        MERCHANT_ORDERS_URL, params={"merchant_id": str(parties.merchant.id)}, headers=owner_headers
    )
    other = await client.get(
        MERCHANT_ORDERS_URL, params={"merchant_id": str(second.id)}, headers=owner_headers
    )
    assert str(order.id) in [i["id"] for i in first.json()["items"]]
    assert other.json()["items"] == []


# ---------------------------------------------------------------------------
# Detail


async def test_detail_masks_phone_and_hides_address_until_accepted(
    client: AsyncClient, parties: Parties, order: Order, owner_headers: dict[str, str]
) -> None:
    assert parties.customer.phone is not None

    before = await client.get(merchant_order_url(order.id), headers=owner_headers)

    assert before.status_code == 200, before.text
    body = before.json()
    assert body["customer_phone_masked"] == mask_phone(parties.customer.phone)
    assert body["delivery_address"] is None
    assert body["accepted_at"] is None
    assert parties.customer.phone not in before.text
    assert "Bole road" not in before.text
    assert body["items"][0]["quantity"] == QUANTITY
    assert [h["to_status"] for h in body["history"]] == ["pending_payment", "payment_confirmed"]

    await client.post(merchant_order_url(order.id, "accept"), json=ACCEPT, headers=owner_headers)
    after = (await client.get(merchant_order_url(order.id), headers=owner_headers)).json()

    assert after["delivery_address"]["address_text"] == "Bole road, house 12"
    assert after["delivery_address"]["latitude"] == pytest.approx(8.55)
    assert after["delivery_address"]["longitude"] == pytest.approx(39.27)
    assert after["accepted_at"] is not None
    assert after["customer_phone_masked"] == mask_phone(parties.customer.phone)


async def test_unpaid_and_unknown_orders_are_not_found(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    owner_headers: dict[str, str],
) -> None:
    unpaid = await insert_order(db_session, parties.customer, parties.merchant)
    for order_id in (unpaid.id, uuid.uuid4()):
        response = await client.get(merchant_order_url(order_id), headers=owner_headers)
        assert response.status_code == 404
        assert error_code(response) == "ORDER_NOT_FOUND"
    response = await client.post(
        merchant_order_url(unpaid.id, "accept"), json=ACCEPT, headers=owner_headers
    )
    assert response.status_code == 404
    assert await _status(db_session, unpaid.id) == S.PENDING_PAYMENT


async def test_malformed_order_id_is_422(
    client: AsyncClient, owner_headers: dict[str, str]
) -> None:
    response = await client.get(merchant_order_url("not-a-uuid"), headers=owner_headers)
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# Accept, preparing, ready


async def test_accept_records_prep_minutes(
    client: AsyncClient, db_session: AsyncSession, order: Order, owner_headers: dict[str, str]
) -> None:
    response = await client.post(
        merchant_order_url(order.id, "accept"), json={"prep_minutes": 35}, headers=owner_headers
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "accepted"
    assert response.json()["prep_minutes"] == 35
    history = await history_rows(db_session, order.id)
    assert (history[-1].from_status, history[-1].to_status) == (S.PAYMENT_CONFIRMED, S.ACCEPTED)
    assert history[-1].meta == {"prep_minutes": 35}


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"prep_minutes": 4},
        {"prep_minutes": 121},
        {"prep_minutes": "soon"},
        {"prep_minutes": 30, "x": 1},
    ],
)
async def test_accept_validation_errors(
    client: AsyncClient,
    db_session: AsyncSession,
    order: Order,
    owner_headers: dict[str, str],
    body: dict[str, object],
) -> None:
    response = await client.post(
        merchant_order_url(order.id, "accept"), json=body, headers=owner_headers
    )
    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"
    assert await _status(db_session, order.id) == S.PAYMENT_CONFIRMED


@pytest.mark.parametrize("prep_minutes", [5, 120])
async def test_accept_prep_minutes_bounds(
    client: AsyncClient, order: Order, owner_headers: dict[str, str], prep_minutes: int
) -> None:
    response = await client.post(
        merchant_order_url(order.id, "accept"),
        json={"prep_minutes": prep_minutes},
        headers=owner_headers,
    )
    assert response.status_code == 200


async def test_accept_twice_is_a_conflict(
    client: AsyncClient, order: Order, owner_headers: dict[str, str]
) -> None:
    url = merchant_order_url(order.id, "accept")
    assert (await client.post(url, json=ACCEPT, headers=owner_headers)).status_code == 200

    again = await client.post(url, json=ACCEPT, headers=owner_headers)

    assert again.status_code == 409
    assert error_code(again) == "INVALID_TRANSITION"
    assert again.json()["error"]["details"]["current_status"] == "accepted"


async def test_preparing_then_ready(
    client: AsyncClient, order: Order, owner_headers: dict[str, str]
) -> None:
    await client.post(merchant_order_url(order.id, "accept"), json=ACCEPT, headers=owner_headers)

    preparing = await client.post(merchant_order_url(order.id, "preparing"), headers=owner_headers)
    ready = await client.post(merchant_order_url(order.id, "ready"), headers=owner_headers)

    assert preparing.status_code == 200, preparing.text
    assert preparing.json()["status"] == "preparing"
    assert ready.status_code == 200, ready.text
    assert ready.json()["status"] == "ready_for_pickup"


async def test_moves_out_of_order_are_conflicts(
    client: AsyncClient, order: Order, owner_headers: dict[str, str]
) -> None:
    for action in ("preparing", "ready"):
        response = await client.post(merchant_order_url(order.id, action), headers=owner_headers)
        assert response.status_code == 409, action
        assert error_code(response) == "INVALID_TRANSITION"
        assert response.json()["error"]["details"]["allowed_next_statuses"] == [
            "accepted",
            "rejected",
        ]

    await client.post(merchant_order_url(order.id, "accept"), json=ACCEPT, headers=owner_headers)
    skip = await client.post(merchant_order_url(order.id, "ready"), headers=owner_headers)
    assert skip.status_code == 409


# ---------------------------------------------------------------------------
# Reject


async def test_reject_refunds_restores_stock_and_tells_the_customer(
    client: AsyncClient,
    db_session: AsyncSession,
    paid: Checkout,
    order: Order,
    owner_headers: dict[str, str],
) -> None:
    response = await client.post(
        merchant_order_url(order.id, "reject"),
        json={"reason_code": "OTHER", "note": "Oven broke"},
        headers=owner_headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "rejected"
    assert response.json()["cancel_reason"] == "OTHER"
    assert response.json()["delivery_address"] is None

    [refund] = await _refunds(db_session, order.id)
    assert refund.amount_santim == order.total_santim
    assert refund.status == RefundStatus.PROCESSED
    assert refund.reason == "ORDER_REJECTED: OTHER"
    payment = await db_session.scalar(
        select(Payment)
        .where(Payment.checkout_group_id == paid.group.id)
        .execution_options(populate_existing=True)
    )
    assert payment is not None
    assert payment.status == PaymentStatus.PARTIALLY_REFUNDED

    # Only this order's quantity goes back; the other order is untouched.
    assert (await fresh(db_session, paid.product)).stock_qty == STOCK_LEFT + QUANTITY
    assert await _status(db_session, paid.orders[1].id) == S.PAYMENT_CONFIRMED

    event, refunded = (await event_rows(db_session, order.id))[-2:]
    assert refunded.event_type == "order.refund_requested"
    assert refunded.payload["meta"]["amount_santim"] == order.total_santim
    assert event.event_type == "order.status_changed"
    assert event.payload["to_status"] == "rejected"
    assert event.payload["customer_id"] == str(order.customer_id)
    assert event.payload["meta"]["reason_code"] == "OTHER"
    assert event.payload["meta"]["note"] == "Oven broke"
    assert event.payload["meta"]["refund_santim"] == order.total_santim


async def test_rejecting_both_orders_refunds_the_whole_payment(
    client: AsyncClient, db_session: AsyncSession, paid: Checkout, owner_headers: dict[str, str]
) -> None:
    for o in paid.orders:
        response = await client.post(
            merchant_order_url(o.id, "reject"), json=REJECT, headers=owner_headers
        )
        assert response.status_code == 200, response.text
    payment = await db_session.scalar(
        select(Payment)
        .where(Payment.checkout_group_id == paid.group.id)
        .execution_options(populate_existing=True)
    )
    assert payment is not None
    assert payment.status == PaymentStatus.REFUNDED
    assert (await fresh(db_session, paid.product)).stock_qty == STOCK_LEFT + 2 * QUANTITY


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"reason_code": "MERCHANT_TIMEOUT"},  # the system's code, not the merchant's
        {"reason_code": "out_of_stock"},
        {"reason_code": "OTHER"},
        {"reason_code": "OTHER", "note": "   "},
        {"reason_code": "TOO_BUSY", "note": "x" * 501},
    ],
)
async def test_reject_validation_errors(
    client: AsyncClient,
    db_session: AsyncSession,
    order: Order,
    owner_headers: dict[str, str],
    body: dict[str, object],
) -> None:
    response = await client.post(
        merchant_order_url(order.id, "reject"), json=body, headers=owner_headers
    )
    assert response.status_code == 422
    assert await _status(db_session, order.id) == S.PAYMENT_CONFIRMED
    assert await _refunds(db_session, order.id) == []


async def test_reject_twice_refunds_once(
    client: AsyncClient, db_session: AsyncSession, order: Order, owner_headers: dict[str, str]
) -> None:
    url = merchant_order_url(order.id, "reject")
    assert (await client.post(url, json=REJECT, headers=owner_headers)).status_code == 200

    again = await client.post(url, json=REJECT, headers=owner_headers)

    assert again.status_code == 409
    assert error_code(again) == "INVALID_TRANSITION"
    assert len(await _refunds(db_session, order.id)) == 1


async def test_reject_after_accept_is_a_conflict_and_refunds_nothing(
    client: AsyncClient,
    db_session: AsyncSession,
    paid: Checkout,
    order: Order,
    owner_headers: dict[str, str],
) -> None:
    await client.post(merchant_order_url(order.id, "accept"), json=ACCEPT, headers=owner_headers)

    response = await client.post(
        merchant_order_url(order.id, "reject"), json=REJECT, headers=owner_headers
    )

    assert response.status_code == 409
    assert await _status(db_session, order.id) == S.ACCEPTED
    assert await _refunds(db_session, order.id) == []
    assert (await fresh(db_session, paid.product)).stock_qty == STOCK_LEFT


# ---------------------------------------------------------------------------
# Accept timeout


async def test_payment_confirmed_schedules_the_timeout(
    db_session: AsyncSession, parties: Parties, sent_tasks: list[SentTask]
) -> None:
    order = await insert_order(db_session, parties.customer, parties.merchant)
    await confirm_paid(db_session, [order.id])
    assert sent_tasks == []  # only after the commit

    await db_session.commit()

    assert sent_tasks == [
        SentTask(
            ACCEPT_TIMEOUT_TASK,
            (str(order.id),),
            float(str(DEFAULT_VALUES["merchant_accept_timeout_sec"])),
        )
    ]


async def test_timeout_rejects_an_unanswered_order(
    db_session: AsyncSession,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    fake: FakeProvider,
    paid: Checkout,
    order: Order,
) -> None:
    await db_session.commit()

    assert await service.expire_unaccepted(db_sessionmaker, fake, order.id, datetime.now(UTC))

    assert await _status(db_session, order.id) == S.REJECTED
    last = (await history_rows(db_session, order.id))[-1]
    assert last.actor_role == ActorRole.SYSTEM
    assert last.reason == "MERCHANT_TIMEOUT"
    [refund] = await _refunds(db_session, order.id)
    assert refund.amount_santim == order.total_santim
    assert refund.reason == "ORDER_REJECTED: MERCHANT_TIMEOUT"
    assert (await fresh(db_session, paid.product)).stock_qty == STOCK_LEFT + QUANTITY


async def test_timeout_after_accept_does_nothing(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    fake: FakeProvider,
    order: Order,
    owner_headers: dict[str, str],
) -> None:
    await client.post(merchant_order_url(order.id, "accept"), json=ACCEPT, headers=owner_headers)

    assert not await service.expire_unaccepted(db_sessionmaker, fake, order.id, datetime.now(UTC))

    assert await _status(db_session, order.id) == S.ACCEPTED
    assert await _refunds(db_session, order.id) == []


async def test_accept_after_timeout_is_a_conflict(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    fake: FakeProvider,
    order: Order,
    owner_headers: dict[str, str],
) -> None:
    await db_session.commit()
    assert await service.expire_unaccepted(db_sessionmaker, fake, order.id, datetime.now(UTC))

    response = await client.post(
        merchant_order_url(order.id, "accept"), json=ACCEPT, headers=owner_headers
    )

    assert response.status_code == 409
    assert response.json()["error"]["details"]["current_status"] == "rejected"


async def test_timeout_runs_once_and_ignores_unknown_orders(
    db_session: AsyncSession,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    fake: FakeProvider,
    order: Order,
) -> None:
    await db_session.commit()
    now = datetime.now(UTC)
    assert await service.expire_unaccepted(db_sessionmaker, fake, order.id, now)
    assert not await service.expire_unaccepted(db_sessionmaker, fake, order.id, now)
    assert not await service.expire_unaccepted(db_sessionmaker, fake, uuid.uuid4(), now)
    assert len(await _refunds(db_session, order.id)) == 1


async def test_list_and_detail_show_the_accept_deadline_while_waiting(
    client: AsyncClient,
    db_session: AsyncSession,
    order: Order,
    owner_headers: dict[str, str],
) -> None:
    timeout = timedelta(seconds=int(str(DEFAULT_VALUES["merchant_accept_timeout_sec"])))
    confirmed_at = next(
        h.created_at
        for h in await history_rows(db_session, order.id)
        if h.to_status == S.PAYMENT_CONFIRMED
    )

    listed = await client.get(MERCHANT_ORDERS_URL, headers=owner_headers)
    detail = await client.get(merchant_order_url(order.id), headers=owner_headers)

    assert listed.status_code == 200, listed.text
    assert detail.status_code == 200, detail.text
    row = next(i for i in listed.json()["items"] if i["id"] == str(order.id))
    expected = confirmed_at + timeout
    assert datetime.fromisoformat(row["accept_deadline_at"]) == expected
    assert datetime.fromisoformat(detail.json()["accept_deadline_at"]) == expected


async def test_accept_deadline_is_null_once_answered(
    client: AsyncClient, paid: Checkout, owner_headers: dict[str, str]
) -> None:
    accepted, rejected = paid.orders
    await client.post(merchant_order_url(accepted.id, "accept"), json=ACCEPT, headers=owner_headers)
    await client.post(merchant_order_url(rejected.id, "reject"), json=REJECT, headers=owner_headers)

    listed = await client.get(MERCHANT_ORDERS_URL, headers=owner_headers)

    assert [i["accept_deadline_at"] for i in listed.json()["items"]] == [None, None]
    for order in paid.orders:
        detail = await client.get(merchant_order_url(order.id), headers=owner_headers)
        assert detail.json()["accept_deadline_at"] is None


def test_accept_deadline_needs_payment_confirmed() -> None:
    confirmed_at = datetime(2026, 12, 15, 9, 0, tzinfo=UTC)
    assert service._accept_deadline(S.PAYMENT_CONFIRMED, confirmed_at, 300) == datetime(
        2026, 12, 15, 9, 5, tzinfo=UTC
    )
    assert service._accept_deadline(S.ACCEPTED, confirmed_at, 300) is None
    assert service._accept_deadline(S.PAYMENT_CONFIRMED, None, 300) is None


# ---------------------------------------------------------------------------
# Store switch


async def test_close_pauses_new_orders_but_existing_ones_continue(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    order: Order,
    owner_headers: dict[str, str],
) -> None:
    closed = await client.post(f"{STORE_URL}/close", headers=owner_headers)

    assert closed.status_code == 200, closed.text
    assert closed.json()["merchant_id"] == str(parties.merchant.id)
    assert closed.json()["is_open"] is False
    assert (await fresh(db_session, parties.merchant)).is_open is False

    accepted = await client.post(
        merchant_order_url(order.id, "accept"), json=ACCEPT, headers=owner_headers
    )
    assert accepted.status_code == 200

    reopened = await client.post(f"{STORE_URL}/open", headers=owner_headers)
    assert reopened.status_code == 200
    assert reopened.json()["is_open"] is True


async def test_staff_member_can_switch_the_store(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    staff = await user_factory(role=UserRole.MERCHANT_STAFF)
    await _add_staff(db_session, parties.merchant, staff)

    response = await client.post(f"{STORE_URL}/close", headers=auth_headers(staff))

    assert response.status_code == 200
    assert (await fresh(db_session, parties.merchant)).is_open is False


async def test_only_an_approved_merchant_can_open(
    client: AsyncClient,
    db_session: AsyncSession,
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    owner = await user_factory(role=UserRole.MERCHANT_OWNER)
    await insert_merchant(db_session, owner, status=MerchantStatus.SUSPENDED, is_open=False)

    opened = await client.post(f"{STORE_URL}/open", headers=auth_headers(owner))
    closed = await client.post(f"{STORE_URL}/close", headers=auth_headers(owner))

    assert opened.status_code == 409
    assert error_code(opened) == "INVALID_MERCHANT_STATUS"
    assert closed.status_code == 200


async def test_store_switch_needs_a_merchant_id_for_several_merchants(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    owner_headers: dict[str, str],
) -> None:
    second = await insert_merchant(db_session, parties.owner, name="Second Branch")

    ambiguous = await client.post(f"{STORE_URL}/close", headers=owner_headers)
    named = await client.post(
        f"{STORE_URL}/close", params={"merchant_id": str(second.id)}, headers=owner_headers
    )
    malformed = await client.post(
        f"{STORE_URL}/close", params={"merchant_id": "x"}, headers=owner_headers
    )

    assert ambiguous.status_code == 422
    assert error_code(ambiguous) == "MERCHANT_ID_REQUIRED"
    assert named.status_code == 200
    assert (await fresh(db_session, second)).is_open is False
    assert (await fresh(db_session, parties.merchant)).is_open is True
    assert malformed.status_code == 422
