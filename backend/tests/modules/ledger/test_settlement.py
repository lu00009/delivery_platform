"""FX6: an admin cancel or fail with less than a full refund settles the rest.

The settlement (retain_platform or compensate_merchant) is required when the
customer paid, stored on the order, audited, and posted to the ledger in the
same transaction; the customer is left with no balance for the order.
"""

from collections.abc import Callable
from typing import Any

from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.ledger import service as ledger
from app.modules.orders import state_machine
from app.modules.orders.models import Order, OrderStatus
from app.modules.payments.providers import FakeProvider
from app.modules.users.models import User
from tests.modules.ledger.helpers import Prices, balances, insert_priced_order, pay
from tests.modules.orders.helpers import Parties

PRICES = Prices(
    subtotal=40_000,
    delivery_fee=6_000,
    service_fee=1_000,
    discount=3_000,
    commission=4_000,
    courier_earning=4_500,
)  # total 44_000
TOTAL = 44_000
Headers = Callable[[User], dict[str, str]]
BALANCES_URL = "/api/v1/admin/ledger/customer-balances"


def admin_order_url(order_id: object, action: str) -> str:
    return f"/api/v1/admin/orders/{order_id}/{action}"


async def paid_order(session: AsyncSession, parties: Parties, provider: FakeProvider) -> Order:
    order = await insert_priced_order(
        session, parties.customer, parties.merchant, PRICES, courier=parties.courier
    )
    await pay(session, provider, order.checkout_group_id)
    return order


async def post_admin(
    client: AsyncClient, headers: Headers, parties: Parties, url: str, body: dict[str, Any]
) -> Response:
    return await client.post(url, json=body, headers=headers(parties.admin))


async def held(session: AsyncSession, order: Order) -> int:
    return await ledger.customer_held_for_order(session, order)


# ---------------------------------------------------------------------------
# Cancel


async def test_partial_refund_cancel_without_settlement_is_refused_and_changes_nothing(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    provider: FakeProvider,
    auth_headers: Headers,
) -> None:
    order = await paid_order(db_session, parties, provider)

    response = await post_admin(
        client,
        auth_headers,
        parties,
        admin_order_url(order.id, "cancel"),
        {"reason": "Closed", "refund": "partial", "amount_santim": 10_000},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "SETTLEMENT_REQUIRED"
    assert response.json()["error"]["details"] == {"unrefunded_santim": TOTAL - 10_000}
    await db_session.refresh(order)
    assert order.status == OrderStatus.PAYMENT_CONFIRMED
    assert await held(db_session, order) == TOTAL


async def test_no_refund_cancel_retain_platform_settles_and_is_audited(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    provider: FakeProvider,
    auth_headers: Headers,
) -> None:
    order = await paid_order(db_session, parties, provider)

    response = await post_admin(
        client,
        auth_headers,
        parties,
        admin_order_url(order.id, "cancel"),
        {
            "reason": "Customer no-show",
            "refund": "none",
            "settlement": {"choice": "retain_platform", "reason": "Policy 4.2"},
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["settlement"], body["settlement_reason"]) == ("retain_platform", "Policy 4.2")
    assert await held(db_session, order) == 0
    assert (await balances(db_session)).get("platform") == TOTAL
    audit = await db_session.scalar(
        select(AuditLog).where(AuditLog.entity_id == order.id, AuditLog.action == "order.cancel")
    )
    assert audit is not None and audit.after is not None
    assert audit.after["settlement"] == "retain_platform"
    assert audit.after["settled_santim"] == TOTAL


async def test_partial_refund_cancel_compensate_merchant(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    provider: FakeProvider,
    auth_headers: Headers,
) -> None:
    order = await paid_order(db_session, parties, provider)

    response = await post_admin(
        client,
        auth_headers,
        parties,
        admin_order_url(order.id, "cancel"),
        {
            "reason": "Late",
            "refund": "partial",
            "amount_santim": 4_000,
            "settlement": {"choice": "compensate_merchant", "reason": "Food was ready"},
        },
    )

    assert response.status_code == 200, response.text
    assert await held(db_session, order) == 0
    books = await balances(db_session)
    merchant = ledger.merchant_account(parties.merchant.id)
    assert books[merchant] == PRICES.subtotal - PRICES.commission
    # Cancelled before pickup: the courier earns nothing.
    assert ledger.courier_account(parties.courier.id) not in books
    kept = TOTAL - 4_000
    assert books["platform"] == kept - (PRICES.subtotal - PRICES.commission)


async def test_full_refund_cancel_needs_no_settlement(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    provider: FakeProvider,
    auth_headers: Headers,
) -> None:
    order = await paid_order(db_session, parties, provider)

    response = await post_admin(
        client,
        auth_headers,
        parties,
        admin_order_url(order.id, "cancel"),
        {"reason": "Closed", "refund": "full"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["settlement"] is None
    assert await held(db_session, order) == 0


# ---------------------------------------------------------------------------
# Fail


async def test_fail_after_pickup_compensate_merchant_pays_the_courier(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    provider: FakeProvider,
    auth_headers: Headers,
) -> None:
    order = await paid_order(db_session, parties, provider)
    for status, user in (
        (OrderStatus.ACCEPTED, parties.owner),
        (OrderStatus.PREPARING, parties.owner),
        (OrderStatus.READY_FOR_PICKUP, parties.owner),
        (OrderStatus.PICKED_UP, parties.courier_user),
    ):
        await state_machine.transition(
            db_session, order.id, status, state_machine.Actor.from_user(user)
        )

    response = await post_admin(
        client,
        auth_headers,
        parties,
        admin_order_url(order.id, "fail"),
        {
            "reason": "Customer unreachable",
            "settlement": {"choice": "compensate_merchant", "reason": "Not their fault"},
        },
    )

    assert response.status_code == 200, response.text
    books = await balances(db_session)
    assert books[ledger.courier_account(parties.courier.id)] == PRICES.courier_earning
    assert books[ledger.merchant_account(parties.merchant.id)] == (
        PRICES.subtotal - PRICES.commission
    )
    assert await held(db_session, order) == 0


async def test_fail_of_a_paid_order_without_settlement_is_refused(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    provider: FakeProvider,
    auth_headers: Headers,
) -> None:
    order = await paid_order(db_session, parties, provider)

    response = await post_admin(
        client, auth_headers, parties, admin_order_url(order.id, "fail"), {"reason": "Fraud"}
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "SETTLEMENT_REQUIRED"


async def test_fail_of_an_unpaid_order_needs_no_settlement(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    auth_headers: Headers,
) -> None:
    order = await insert_priced_order(db_session, parties.customer, parties.merchant, PRICES)

    response = await post_admin(
        client, auth_headers, parties, admin_order_url(order.id, "fail"), {"reason": "Fraud"}
    )

    assert response.status_code == 200, response.text


# ---------------------------------------------------------------------------
# GET /admin/ledger/customer-balances


async def test_customer_balances_lists_only_non_zero_accounts(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    provider: FakeProvider,
    auth_headers: Headers,
) -> None:
    await paid_order(db_session, parties, provider)  # paid, not delivered: held

    response = await client.get(BALANCES_URL, headers=auth_headers(parties.admin))

    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert {"customer_id": str(parties.customer.id), "balance_santim": TOTAL} in items
    assert all(i["balance_santim"] != 0 for i in items)


async def test_customer_balances_requires_an_admin(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    assert (await client.get(BALANCES_URL)).status_code == 401
    forbidden = await client.get(BALANCES_URL, headers=auth_headers(parties.customer))
    assert forbidden.status_code == 403


async def test_customer_balances_validation(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    response = await client.get(
        BALANCES_URL, params={"page": 0}, headers=auth_headers(parties.admin)
    )
    assert response.status_code == 422
