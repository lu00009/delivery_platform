"""GET /admin/stats/overview: totals, today's activity, the 30 s cache."""

from datetime import datetime

import pytest
from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.couriers.models import CourierStatus
from app.modules.merchants.models import MerchantStatus
from app.modules.orders import attention
from app.modules.orders.models import Order, OrderStatus
from app.modules.stats import service
from app.modules.stats.schemas import OverviewOut
from app.modules.users.models import UserRole
from tests.factories import UserFactory
from tests.modules.admins.helpers import AuthHeaders, error_code, make_admin
from tests.modules.couriers.helpers import insert_courier
from tests.modules.merchants.helpers import insert_merchant
from tests.modules.orders.helpers import advance, insert_order, insert_parties

OVERVIEW_URL = "/api/v1/admin/stats/overview"


async def db_now(session: AsyncSession) -> datetime:
    """The transaction time: what created_at holds for rows inserted in this test."""
    now: datetime | None = await session.scalar(select(func.now()))
    assert now is not None
    return now


def by_status(overview: OverviewOut) -> dict[OrderStatus, int]:
    return {s.status: s.count for s in overview.orders_today_by_status}


async def test_compute_overview(db_session: AsyncSession, user_factory: UserFactory) -> None:
    now = await db_now(db_session)
    before = await service.compute_overview(db_session, now)

    parties = await insert_parties(db_session)  # one customer, one approved courier
    owner = await user_factory(role=UserRole.MERCHANT_OWNER)
    await insert_merchant(db_session, owner, status=MerchantStatus.APPROVED)
    await insert_merchant(db_session, owner, status=MerchantStatus.SUBMITTED)
    online_user = await user_factory(role=UserRole.COURIER)
    await insert_courier(db_session, online_user, status=CourierStatus.APPROVED, is_online=True)

    delivered = await insert_order(
        db_session, parties.customer, parties.merchant, courier=parties.courier
    )
    await advance(db_session, parties, delivered.id, OrderStatus.DELIVERED)
    cancelled = await insert_order(db_session, parties.customer, parties.merchant)
    await advance(db_session, parties, cancelled.id, OrderStatus.CANCELLED)
    flagged = await insert_order(db_session, parties.customer, parties.merchant)
    attention.set_flag(flagged, "no_courier_found", now)
    await db_session.flush()

    after = await service.compute_overview(db_session, now)

    assert after.customers_total == before.customers_total + 1
    # insert_parties' merchant and one more are approved; the submitted one is not.
    assert after.merchants_approved == before.merchants_approved + 2
    assert after.couriers_approved == before.couriers_approved + 2
    assert after.couriers_online == before.couriers_online + 1
    assert after.orders_today == before.orders_today + 3
    counts, base = by_status(after), by_status(before)
    assert counts[OrderStatus.DELIVERED] == base[OrderStatus.DELIVERED] + 1
    assert counts[OrderStatus.CANCELLED] == base[OrderStatus.CANCELLED] + 1
    assert counts[OrderStatus.PENDING_PAYMENT] == base[OrderStatus.PENDING_PAYMENT] + 1
    assert len(after.orders_today_by_status) == len(OrderStatus)
    assert after.deliveries_completed_today == before.deliveries_completed_today + 1
    assert after.orders_cancelled_today == before.orders_cancelled_today + 1
    assert after.sales_today_santim == before.sales_today_santim + delivered.total_santim
    # commission 2 500 + delivery fee 5 000 - courier 4 000 + service fee 500
    assert after.platform_earnings_today_santim == before.platform_earnings_today_santim + 4_000
    assert after.orders_needing_attention == before.orders_needing_attention + 1


async def test_endpoint_is_cached_for_30_seconds(
    client: AsyncClient,
    auth_headers: AuthHeaders,
    user_factory: UserFactory,
    db_session: AsyncSession,
    redis: Redis,
) -> None:
    headers = auth_headers(await make_admin(user_factory, db_session, "support"))

    first = await client.get(OVERVIEW_URL, headers=headers)
    await user_factory(role=UserRole.CUSTOMER)
    cached = await client.get(OVERVIEW_URL, headers=headers)
    ttl = await redis.ttl(service.CACHE_KEY)
    await redis.delete(service.CACHE_KEY)
    fresh = await client.get(OVERVIEW_URL, headers=headers)

    assert first.status_code == 200, first.text
    assert cached.json() == first.json()
    assert 0 < ttl <= 30
    assert fresh.json()["customers_total"] == first.json()["customers_total"] + 1


async def test_flagged_count_ignores_other_days_for_today_numbers(
    db_session: AsyncSession,
) -> None:
    now = await db_now(db_session)
    parties = await insert_parties(db_session)
    order = await insert_order(db_session, parties.customer, parties.merchant)
    before = await service.compute_overview(db_session, now)
    # Move the order to yesterday: it leaves today's counts.
    order.created_at = now.replace(year=now.year - 1)
    await db_session.flush()

    after = await service.compute_overview(db_session, now)

    assert after.orders_today == before.orders_today - 1
    assert await db_session.get(Order, order.id) is not None


@pytest.mark.parametrize("role", [UserRole.CUSTOMER, UserRole.COURIER])
async def test_forbidden_roles(
    client: AsyncClient, auth_headers: AuthHeaders, user_factory: UserFactory, role: UserRole
) -> None:
    user = await user_factory(role=role)

    response = await client.get(OVERVIEW_URL, headers=auth_headers(user))

    assert (response.status_code, error_code(response)) == (403, "FORBIDDEN")


async def test_unauthorised_and_no_permission(
    client: AsyncClient,
    auth_headers: AuthHeaders,
    user_factory: UserFactory,
    db_session: AsyncSession,
) -> None:
    no_role = await make_admin(user_factory, db_session, None)

    assert (await client.get(OVERVIEW_URL)).status_code == 401
    denied = await client.get(OVERVIEW_URL, headers=auth_headers(no_role))
    assert (denied.status_code, error_code(denied)) == (403, "PERMISSION_DENIED")
