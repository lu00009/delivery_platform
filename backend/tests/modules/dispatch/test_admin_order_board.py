"""Admin order board: list filters, order detail, couriers near an order, live map."""

import uuid
from datetime import datetime, timedelta

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.storage import InMemoryStorage
from app.modules.browse.router import utc_now
from app.modules.deliveries.models import DeliveryIssue, DeliveryIssueType
from app.modules.dispatch.geo import CourierGeo
from app.modules.orders.models import Order, OrderStatus
from app.modules.payments.models import Refund, RefundStatus
from app.modules.users.models import UserRole
from tests.factories import UserFactory
from tests.modules.admins.helpers import make_admin
from tests.modules.dispatch.conftest import Headers
from tests.modules.dispatch.helpers import (
    ADMIN_ORDERS_URL,
    accepted_order,
    add_courier,
    assign_through_offer,
    put_on_shift,
    to_status,
)
from tests.modules.orders.helpers import Parties, error_code, insert_order

LIVE_MAP_URL = "/api/v1/admin/live-map"


@pytest.fixture(autouse=True)
def pinned_clock(app: FastAPI, now: datetime) -> None:
    app.dependency_overrides[utc_now] = lambda: now


@pytest.fixture
async def assigned(
    db_session: AsyncSession, parties: Parties, geo: CourierGeo, now: datetime
) -> Order:
    order = await accepted_order(db_session, parties)
    await to_status(db_session, parties, order.id, OrderStatus.READY_FOR_PICKUP)
    await put_on_shift(db_session, geo, parties.courier, km=1, seen_at=now)
    return await assign_through_offer(
        db_session, geo, order.id, parties.courier, parties.courier_user, now
    )


# ---------------------------------------------------------------------------
# Detail


async def test_detail_has_history_payment_offers_and_issues(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    assigned: Order,
    storage: InMemoryStorage,
    auth_headers: Headers,
) -> None:
    db_session.add(
        DeliveryIssue(
            order_id=assigned.id,
            courier_id=parties.courier.id,
            type=DeliveryIssueType.MERCHANT_NOT_READY,
            note="Still cooking",
            photo_key="delivery-issues/x.jpg",
        )
    )
    await db_session.flush()

    response = await client.get(
        f"{ADMIN_ORDERS_URL}/{assigned.id}", headers=auth_headers(parties.admin)
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "courier_assigned"
    assert body["customer"]["id"] == str(parties.customer.id)
    assert body["customer"]["phone"] == parties.customer.phone
    assert body["merchant"]["name"] == parties.merchant.name
    assert body["merchant"]["latitude"] is not None
    assert body["courier"]["id"] == str(parties.courier.id)
    assert [h["to_status"] for h in body["history"]] == [
        "pending_payment",
        "payment_confirmed",
        "accepted",
        "preparing",
        "ready_for_pickup",
        "courier_assigned",
    ]
    assert body["history"][2]["actor_user_id"] == str(parties.owner.id)
    attempts = body["payment"]["attempts"]
    assert len(attempts) == 1 and attempts[0]["status"] == "succeeded"
    assert body["payment"]["refunds"] == [] and body["payment"]["refunded_santim"] == 0
    assert [(o["courier_id"], o["status"]) for o in body["offers"]] == [
        (str(parties.courier.id), "accepted")
    ]
    assert body["offers"][0]["courier_name"] == parties.courier.full_name
    [issue] = body["delivery_issues"]
    assert issue["type"] == "MERCHANT_NOT_READY"
    assert issue["photo_url"].startswith(f"{storage.base_url}/private/delivery-issues/x.jpg")
    assert issue["photo_url_expires_in"] == 300
    assert body["allowed_actions"] == ["reassign", "cancel", "fail"]


async def test_detail_lists_the_orders_refunds(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    assigned: Order,
    auth_headers: Headers,
) -> None:
    response = await client.get(
        f"{ADMIN_ORDERS_URL}/{assigned.id}", headers=auth_headers(parties.admin)
    )
    payment_id = response.json()["payment"]["attempts"][0]["id"]
    db_session.add_all(
        [
            Refund(
                payment_id=uuid.UUID(payment_id),
                order_id=assigned.id,
                amount_santim=1_000,
                reason="r",
                status=RefundStatus.MANUAL_REQUIRED,
            ),
            Refund(
                payment_id=uuid.UUID(payment_id),
                order_id=assigned.id,
                amount_santim=500,
                reason="r",
                status=RefundStatus.FAILED,
            ),
        ]
    )
    await db_session.flush()

    response = await client.get(
        f"{ADMIN_ORDERS_URL}/{assigned.id}", headers=auth_headers(parties.admin)
    )

    payment = response.json()["payment"]
    assert [r["status"] for r in payment["refunds"]] == ["manual_required", "failed"]
    assert payment["refunded_santim"] == 1_000


async def test_detail_of_a_missing_order_is_404(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    response = await client.get(
        f"{ADMIN_ORDERS_URL}/{uuid.uuid4()}", headers=auth_headers(parties.admin)
    )

    assert response.status_code == 404
    assert error_code(response) == "ORDER_NOT_FOUND"


async def test_detail_with_a_bad_id_is_422(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    response = await client.get(f"{ADMIN_ORDERS_URL}/nope", headers=auth_headers(parties.admin))

    assert response.status_code == 422


async def test_detail_needs_a_signed_in_admin(client: AsyncClient, assigned: Order) -> None:
    response = await client.get(f"{ADMIN_ORDERS_URL}/{assigned.id}")

    assert response.status_code == 401


async def test_detail_is_forbidden_to_other_roles_and_roleless_admins(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    assigned: Order,
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    roleless = await make_admin(user_factory, db_session, None)

    as_customer = await client.get(
        f"{ADMIN_ORDERS_URL}/{assigned.id}", headers=auth_headers(parties.customer)
    )
    as_roleless = await client.get(
        f"{ADMIN_ORDERS_URL}/{assigned.id}", headers=auth_headers(roleless)
    )

    assert as_customer.status_code == 403
    assert error_code(as_customer) == "FORBIDDEN"
    assert as_roleless.status_code == 403
    assert error_code(as_roleless) == "PERMISSION_DENIED"


# ---------------------------------------------------------------------------
# List filters


async def test_list_filters_by_merchant_courier_and_day(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    assigned: Order,
    auth_headers: Headers,
    now: datetime,
) -> None:
    other = await insert_order(db_session, parties.customer, parties.merchant)
    headers = auth_headers(parties.admin)

    by_courier = await client.get(
        ADMIN_ORDERS_URL, params={"courier_id": str(parties.courier.id)}, headers=headers
    )
    by_merchant = await client.get(
        ADMIN_ORDERS_URL, params={"merchant_id": str(parties.merchant.id)}, headers=headers
    )
    by_other_merchant = await client.get(
        ADMIN_ORDERS_URL, params={"merchant_id": str(uuid.uuid4())}, headers=headers
    )
    tomorrow = (now + timedelta(days=2)).date().isoformat()
    future = await client.get(
        ADMIN_ORDERS_URL, params={"from_date": tomorrow, "to_date": tomorrow}, headers=headers
    )

    assert [o["id"] for o in by_courier.json()["items"]] == [str(assigned.id)]
    assert {o["id"] for o in by_merchant.json()["items"]} == {str(assigned.id), str(other.id)}
    assert by_other_merchant.json()["items"] == []
    assert future.json()["items"] == []


async def test_list_refuses_a_reversed_date_range(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    response = await client.get(
        ADMIN_ORDERS_URL,
        params={"from_date": "2026-12-10", "to_date": "2026-12-01"},
        headers=auth_headers(parties.admin),
    )

    assert response.status_code == 422
    assert error_code(response) == "INVALID_DATE_RANGE"


# ---------------------------------------------------------------------------
# Couriers near an order


async def test_nearby_couriers_nearest_first_with_busy_ones_flagged(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    geo: CourierGeo,
    auth_headers: Headers,
    now: datetime,
) -> None:
    order = await accepted_order(db_session, parties)
    _, near = await add_courier(db_session, geo, km=1, seen_at=now)
    _, far = await add_courier(db_session, geo, km=4, seen_at=now - timedelta(minutes=5))
    _, busy = await add_courier(db_session, geo, km=2, seen_at=now)
    await insert_order(db_session, parties.customer, parties.merchant, courier=busy)
    await add_courier(db_session, geo, km=3, seen_at=now, online=False)
    await add_courier(db_session, geo, km=30, seen_at=now)

    response = await client.get(
        f"{ADMIN_ORDERS_URL}/{order.id}/couriers", headers=auth_headers(parties.admin)
    )

    assert response.status_code == 200, response.text
    rows = response.json()
    assert [r["id"] for r in rows] == [str(near.id), str(busy.id), str(far.id)]
    by_id = {r["id"]: r for r in rows}
    assert by_id[str(near.id)]["assignable"] is True
    assert by_id[str(near.id)]["location_fresh"] is True
    assert 900 < by_id[str(near.id)]["distance_m"] < 1_300
    assert by_id[str(busy.id)]["assignable"] is False
    assert by_id[str(busy.id)]["active_order_id"] is not None
    assert by_id[str(far.id)]["location_fresh"] is False


async def test_nearby_couriers_radius_is_validated(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, auth_headers: Headers
) -> None:
    order = await accepted_order(db_session, parties)

    response = await client.get(
        f"{ADMIN_ORDERS_URL}/{order.id}/couriers",
        params={"radius_m": 100},
        headers=auth_headers(parties.admin),
    )

    assert response.status_code == 422


async def test_nearby_couriers_of_a_missing_order_is_404(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    response = await client.get(
        f"{ADMIN_ORDERS_URL}/{uuid.uuid4()}/couriers", headers=auth_headers(parties.admin)
    )

    assert response.status_code == 404
    assert error_code(response) == "ORDER_NOT_FOUND"


async def test_nearby_couriers_needs_orders_manage(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    order = await accepted_order(db_session, parties)
    support = await make_admin(user_factory, db_session, "support")

    anonymous = await client.get(f"{ADMIN_ORDERS_URL}/{order.id}/couriers")
    as_support = await client.get(
        f"{ADMIN_ORDERS_URL}/{order.id}/couriers", headers=auth_headers(support)
    )

    assert anonymous.status_code == 401
    assert as_support.status_code == 403
    assert error_code(as_support) == "PERMISSION_DENIED"


# ---------------------------------------------------------------------------
# Live map


async def test_live_map_shows_online_couriers_and_active_deliveries(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    geo: CourierGeo,
    assigned: Order,
    auth_headers: Headers,
    now: datetime,
) -> None:
    await add_courier(db_session, geo, km=2, seen_at=now, online=False)
    unpaid = await insert_order(db_session, parties.customer, parties.merchant)

    response = await client.get(LIVE_MAP_URL, headers=auth_headers(parties.admin))

    assert response.status_code == 200, response.text
    body = response.json()
    [courier] = body["couriers"]
    assert courier["id"] == str(parties.courier.id)
    assert courier["active_order_id"] == str(assigned.id)
    assert courier["active_order_short_code"] == assigned.short_code
    assert courier["location_fresh"] is True
    delivery_ids = [d["order_id"] for d in body["deliveries"]]
    assert str(assigned.id) in delivery_ids
    assert str(unpaid.id) not in delivery_ids
    [delivery] = [d for d in body["deliveries"] if d["order_id"] == str(assigned.id)]
    assert delivery["pickup"] is not None and delivery["dropoff"]["latitude"] is not None
    assert body["truncated"] is False


async def test_live_map_needs_an_admin_with_orders_view(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    roleless = await make_admin(user_factory, db_session, None)

    anonymous = await client.get(LIVE_MAP_URL)
    as_courier = await client.get(LIVE_MAP_URL, headers=auth_headers(parties.courier_user))
    as_roleless = await client.get(LIVE_MAP_URL, headers=auth_headers(roleless))

    assert anonymous.status_code == 401
    assert as_courier.status_code == 403
    assert as_roleless.status_code == 403


async def test_support_can_view_but_not_reassign(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Order,
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    support = await make_admin(user_factory, db_session, "support")

    detail = await client.get(f"{ADMIN_ORDERS_URL}/{assigned.id}", headers=auth_headers(support))
    reassign = await client.post(
        f"{ADMIN_ORDERS_URL}/{assigned.id}/reassign",
        json={"courier_id": None, "reason": "x"},
        headers=auth_headers(support),
    )

    assert detail.status_code == 200
    assert reassign.status_code == 403


async def test_customer_role_users_never_reach_admin_routes(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers
) -> None:
    customer = await user_factory(role=UserRole.CUSTOMER)

    response = await client.get(LIVE_MAP_URL, headers=auth_headers(customer))

    assert response.status_code == 403
