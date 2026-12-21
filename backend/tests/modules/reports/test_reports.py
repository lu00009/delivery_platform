"""/admin/reports/*: the six reports and their CSV exports."""

import csv
import io
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ExternalServiceError
from app.core.storage import InMemoryStorage
from app.modules.orders import state_machine
from app.modules.orders.models import OrderStatus
from app.modules.orders.state_machine import Actor
from app.modules.payments.providers import FakeProvider
from app.modules.reports import service
from app.modules.reports.router import get_export_enqueuer
from app.modules.reports.schemas import Granularity
from app.modules.users.models import User
from tests.factories import UserFactory
from tests.modules.admins.helpers import make_admin
from tests.modules.ledger.helpers import Prices, deliver, insert_priced_order, pay
from tests.modules.orders.helpers import Parties, error_code

Headers = Callable[[User], dict[str, str]]
REPORTS_URL = "/api/v1/admin/reports"
EXPORTS_URL = f"{REPORTS_URL}/exports"
PRICES = Prices(subtotal=30_000, commission=3_000, courier_earning=4_000)  # total 35_500
TODAY = datetime.now(ZoneInfo("Africa/Addis_Ababa")).date()


def day_range(start: date = TODAY, end: date = TODAY) -> dict[str, str]:
    return {"from_date": start.isoformat(), "to_date": end.isoformat()}


@pytest.fixture
def admin_headers(parties: Parties, auth_headers: Headers) -> dict[str, str]:
    return auth_headers(parties.admin)


@pytest.fixture
async def activity(db_session: AsyncSession, parties: Parties, provider: FakeProvider) -> None:
    """Today: one delivered order, one the merchant rejected, one the customer abandoned."""
    delivered = await insert_priced_order(
        db_session, parties.customer, parties.merchant, PRICES, courier=parties.courier
    )
    await pay(db_session, provider, delivered.checkout_group_id)
    await deliver(db_session, parties.owner, parties.courier_user, delivered.id)

    rejected = await insert_priced_order(db_session, parties.customer, parties.merchant, PRICES)
    await pay(db_session, provider, rejected.checkout_group_id)
    await state_machine.transition(
        db_session,
        rejected.id,
        OrderStatus.REJECTED,
        Actor.from_user(parties.owner),
        reason="OUT_OF_STOCK",
    )

    abandoned = await insert_priced_order(db_session, parties.customer, parties.merchant, PRICES)
    await state_machine.transition(
        db_session,
        abandoned.id,
        OrderStatus.CANCELLED,
        Actor.from_user(parties.customer),
        reason="Ordered by mistake",
    )


# ---------------------------------------------------------------------------
# Reports


async def test_sales_by_day(
    client: AsyncClient, activity: None, admin_headers: dict[str, str]
) -> None:
    response = await client.get(
        f"{REPORTS_URL}/sales",
        params=day_range(TODAY - timedelta(days=1)),
        headers=admin_headers,
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert [r["period_start"] for r in body["rows"]] == [
        (TODAY - timedelta(days=1)).isoformat(),
        TODAY.isoformat(),
    ]
    assert body["rows"][0]["paid_orders"] == 0  # empty buckets are listed too
    today = body["rows"][1]
    assert today["paid_orders"] == 2
    assert today["delivered_orders"] == 1
    assert today["cancelled_orders"] == 1  # the rejected one; the abandoned one was never paid
    assert today["gmv_santim"] == 30_000
    assert today["total_santim"] == PRICES.total
    assert today["commission_santim"] == 3_000
    assert today["courier_earning_santim"] == 4_000
    assert body["totals"]["delivered_orders"] == 1
    assert body["totals"]["period_start"] == (TODAY - timedelta(days=1)).isoformat()


@pytest.mark.parametrize(
    ("granularity", "day", "expected"),
    [
        (Granularity.WEEK, date(2026, 12, 17), date(2026, 12, 14)),
        (Granularity.MONTH, date(2026, 12, 17), date(2026, 12, 1)),
        (Granularity.DAY, date(2026, 12, 17), date(2026, 12, 17)),
    ],
)
def test_buckets_start_on_monday_or_the_first(
    granularity: Granularity, day: date, expected: date
) -> None:
    assert service._bucket_start(day, granularity) == expected


async def test_sales_by_month_spans_partial_months(
    client: AsyncClient, admin_headers: dict[str, str]
) -> None:
    response = await client.get(
        f"{REPORTS_URL}/sales",
        params={**day_range(date(2026, 1, 20), date(2026, 3, 5)), "granularity": "month"},
        headers=admin_headers,
    )

    assert [r["period_start"] for r in response.json()["rows"]] == [
        "2026-01-01",
        "2026-02-01",
        "2026-03-01",
    ]


async def test_merchants_report(
    client: AsyncClient, parties: Parties, activity: None, admin_headers: dict[str, str]
) -> None:
    response = await client.get(
        f"{REPORTS_URL}/merchants", params=day_range(), headers=admin_headers
    )

    assert response.status_code == 200, response.text
    [row] = response.json()["rows"]
    assert row["merchant_id"] == str(parties.merchant.id)
    assert (row["paid_orders"], row["delivered_orders"], row["rejected_orders"]) == (2, 1, 1)
    assert row["cancelled_orders"] == 0  # the abandoned order was never paid
    assert row["gmv_santim"] == 30_000
    assert row["average_order_santim"] == PRICES.total


async def test_couriers_report(
    client: AsyncClient, parties: Parties, activity: None, admin_headers: dict[str, str]
) -> None:
    response = await client.get(
        f"{REPORTS_URL}/couriers", params=day_range(), headers=admin_headers
    )

    assert response.status_code == 200, response.text
    [row] = response.json()["rows"]
    assert row["courier_id"] == str(parties.courier.id)
    assert row["courier_name"] == parties.courier.full_name
    assert row["delivered_orders"] == 1
    assert row["earnings_santim"] == 4_000
    assert row["offers"] == 0
    assert row["average_delivery_minutes"] == 0.0  # picked up and delivered in one transaction


async def test_cancellations_report(
    client: AsyncClient, activity: None, admin_headers: dict[str, str]
) -> None:
    response = await client.get(
        f"{REPORTS_URL}/cancellations", params=day_range(), headers=admin_headers
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total_orders"] == 2
    rows = {(r["status"], r["actor_role"], r["reason_code"], r["paid"]): r for r in body["rows"]}
    assert set(rows) == {
        ("rejected", "merchant", "OUT_OF_STOCK", True),
        ("cancelled", "customer", None, False),
    }
    assert rows[("rejected", "merchant", "OUT_OF_STOCK", True)]["total_santim"] == PRICES.total


@pytest.mark.parametrize(
    ("reason", "code"),
    [("OUT_OF_STOCK", "OUT_OF_STOCK"), ("Ordered by mistake", None), (None, None), ("A", "A")],
)
def test_reason_code(reason: str | None, code: str | None) -> None:
    assert service.reason_code(reason) == code


async def test_commission_report(
    client: AsyncClient, parties: Parties, activity: None, admin_headers: dict[str, str]
) -> None:
    response = await client.get(
        f"{REPORTS_URL}/commission", params=day_range(), headers=admin_headers
    )

    assert response.status_code == 200, response.text
    body = response.json()
    [row] = body["rows"]
    assert row["merchant_id"] == str(parties.merchant.id)
    assert (row["orders"], row["gmv_santim"], row["commission_santim"]) == (1, 30_000, 3_000)
    assert row["effective_rate_bps"] == 1_000
    assert body["totals"]["commission_santim"] == 3_000


async def test_settlement_report_carries_the_balance_forward(
    client: AsyncClient, parties: Parties, activity: None, admin_headers: dict[str, str]
) -> None:
    today = await client.get(
        f"{REPORTS_URL}/settlement",
        params={**day_range(), "party_type": "merchant"},
        headers=admin_headers,
    )
    tomorrow = TODAY + timedelta(days=1)
    later = await client.get(
        f"{REPORTS_URL}/settlement",
        params={**day_range(tomorrow, tomorrow), "party_type": "merchant"},
        headers=admin_headers,
    )
    couriers = await client.get(
        f"{REPORTS_URL}/settlement",
        params={**day_range(), "party_type": "courier"},
        headers=admin_headers,
    )

    assert today.status_code == 200, today.text
    [row] = today.json()["rows"]
    assert row["name"] == parties.merchant.name
    assert row["opening_balance_santim"] == 0
    assert row["earned_santim"] == 27_000
    assert row["closing_balance_santim"] == 27_000
    [carried] = later.json()["rows"]
    assert carried["opening_balance_santim"] == carried["closing_balance_santim"] == 27_000
    assert carried["earned_santim"] == 0
    [courier] = couriers.json()["rows"]
    assert courier["party_id"] == str(parties.courier.id)
    assert courier["closing_balance_santim"] == 4_000


@pytest.mark.parametrize(
    "report", ["sales", "merchants", "couriers", "cancellations", "commission", "parcels"]
)
async def test_reports_refuse_bad_ranges(
    client: AsyncClient, admin_headers: dict[str, str], report: str
) -> None:
    reversed_range = await client.get(
        f"{REPORTS_URL}/{report}",
        params=day_range(TODAY, TODAY - timedelta(days=1)),
        headers=admin_headers,
    )
    too_long = await client.get(
        f"{REPORTS_URL}/{report}",
        params=day_range(TODAY - timedelta(days=366), TODAY),
        headers=admin_headers,
    )
    one_year = await client.get(
        f"{REPORTS_URL}/{report}",
        params=day_range(TODAY - timedelta(days=365), TODAY),
        headers=admin_headers,
    )
    missing = await client.get(f"{REPORTS_URL}/{report}", headers=admin_headers)

    assert error_code(reversed_range) == "INVALID_DATE_RANGE"
    assert too_long.status_code == 422
    assert error_code(too_long) == "REPORT_RANGE_TOO_LONG"
    assert one_year.status_code == 200
    assert missing.status_code == 422


async def test_settlement_needs_a_party_type(
    client: AsyncClient, admin_headers: dict[str, str]
) -> None:
    response = await client.get(
        f"{REPORTS_URL}/settlement", params=day_range(), headers=admin_headers
    )

    assert response.status_code == 422


async def test_reports_need_reports_view(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    support = await make_admin(user_factory, db_session, "support")
    operations = await make_admin(user_factory, db_session, "operations")
    finance = await make_admin(user_factory, db_session, "finance")
    url = f"{REPORTS_URL}/sales"

    anonymous = await client.get(url, params=day_range())
    as_customer = await client.get(url, params=day_range(), headers=auth_headers(parties.customer))
    as_support = await client.get(url, params=day_range(), headers=auth_headers(support))
    as_operations = await client.get(url, params=day_range(), headers=auth_headers(operations))
    as_finance = await client.get(url, params=day_range(), headers=auth_headers(finance))

    assert anonymous.status_code == 401
    assert as_customer.status_code == 403
    assert error_code(as_support) == "PERMISSION_DENIED"
    assert as_operations.status_code == as_finance.status_code == 200


# ---------------------------------------------------------------------------
# Exports


@pytest.fixture
def queued(app: FastAPI) -> list[uuid.UUID]:
    sent: list[uuid.UUID] = []
    app.dependency_overrides[get_export_enqueuer] = lambda: (
        lambda _session, export_id: sent.append(export_id)
    )
    return sent


def read_csv(storage: InMemoryStorage, export_id: str) -> list[list[str]]:
    body = storage.bodies[("private", f"report-exports/{export_id}.csv")]
    assert body.startswith("﻿".encode())
    return list(csv.reader(io.StringIO(body.decode("utf-8-sig"))))


async def test_short_export_is_ready_at_once(
    client: AsyncClient,
    activity: None,
    storage: InMemoryStorage,
    queued: list[uuid.UUID],
    admin_headers: dict[str, str],
) -> None:
    response = await client.post(
        EXPORTS_URL, json={"report": "sales", **day_range()}, headers=admin_headers
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "ready"
    assert body["params"] == {**day_range(), "granularity": "day"}
    assert body["row_count"] == 2  # today and the totals
    assert body["download_url"].startswith(f"{storage.base_url}/private/report-exports/")
    assert body["download_url_expires_in"] == 300
    assert queued == []
    header, today, totals = read_csv(storage, body["id"])
    assert header[:3] == ["period_start", "paid_orders", "delivered_orders"]
    assert "gmv_etb" in header and "gmv_santim" not in header
    assert today[header.index("gmv_etb")] == "300.00"
    assert today[header.index("total_etb")] == "355.00"
    assert totals[0] == "total"


async def test_long_export_is_queued_and_the_worker_finishes_it(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    activity: None,
    storage: InMemoryStorage,
    queued: list[uuid.UUID],
    admin_headers: dict[str, str],
) -> None:
    params = {**day_range(TODAY - timedelta(days=60)), "party_type": "merchant"}
    response = await client.post(
        EXPORTS_URL, json={"report": "settlement", **params}, headers=admin_headers
    )

    assert response.status_code == 202, response.text
    export_id = response.json()["id"]
    assert response.json()["status"] == "pending"
    assert response.json()["download_url"] is None
    assert queued == [uuid.UUID(export_id)]

    assert await service.generate_queued(db_session, storage, queued[0], datetime.now(UTC))
    # A second run (a redelivered task) does nothing.
    assert not await service.generate_queued(db_session, storage, queued[0], datetime.now(UTC))

    fetched = await client.get(f"{EXPORTS_URL}/{export_id}", headers=admin_headers)
    assert fetched.json()["status"] == "ready"
    assert fetched.json()["download_url"] is not None
    header, row = read_csv(storage, export_id)
    assert row[header.index("name")] == parties.merchant.name
    assert row[header.index("closing_balance_etb")] == "270.00"
    listed = await client.get(EXPORTS_URL, headers=admin_headers)
    assert [e["id"] for e in listed.json()["items"]] == [export_id]


async def test_export_fails_cleanly_when_storage_refuses(
    client: AsyncClient,
    storage: InMemoryStorage,
    queued: list[uuid.UUID],
    admin_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def refuse(*args: Any, **kwargs: Any) -> None:
        raise ExternalServiceError(message="Storage is unavailable.")

    monkeypatch.setattr(storage, "put_object", refuse)

    response = await client.post(
        EXPORTS_URL, json={"report": "couriers", **day_range()}, headers=admin_headers
    )

    assert response.status_code == 201
    assert response.json()["status"] == "failed"
    assert response.json()["error"] == "Storage is unavailable."
    assert response.json()["download_url"] is None


@pytest.mark.parametrize(
    "payload",
    [
        {"report": "settlement"},
        {"report": "sales", "party_type": "merchant"},
        {"report": "merchants", "granularity": "week"},
        {"report": "nope"},
    ],
    ids=["settlement-no-party", "party-on-sales", "granularity-on-merchants", "unknown"],
)
async def test_export_validation(
    client: AsyncClient,
    queued: list[uuid.UUID],
    admin_headers: dict[str, str],
    payload: dict[str, Any],
) -> None:
    response = await client.post(
        EXPORTS_URL, json={**payload, **day_range()}, headers=admin_headers
    )

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_export_range_is_limited_to_a_year(
    client: AsyncClient, queued: list[uuid.UUID], admin_headers: dict[str, str]
) -> None:
    response = await client.post(
        EXPORTS_URL,
        json={"report": "sales", **day_range(TODAY - timedelta(days=400))},
        headers=admin_headers,
    )

    assert error_code(response) == "REPORT_RANGE_TOO_LONG"
    assert queued == []


async def test_exports_are_private_to_whoever_asked(
    client: AsyncClient,
    db_session: AsyncSession,
    queued: list[uuid.UUID],
    user_factory: UserFactory,
    auth_headers: Headers,
    admin_headers: dict[str, str],
) -> None:
    created = await client.post(
        EXPORTS_URL, json={"report": "commission", **day_range()}, headers=admin_headers
    )
    other = auth_headers(await make_admin(user_factory, db_session, "finance"))

    theirs = await client.get(f"{EXPORTS_URL}/{created.json()['id']}", headers=other)
    missing = await client.get(f"{EXPORTS_URL}/{uuid.uuid4()}", headers=admin_headers)
    listed = await client.get(EXPORTS_URL, headers=other)

    assert theirs.status_code == missing.status_code == 404
    assert error_code(theirs) == "EXPORT_NOT_FOUND"
    assert listed.json()["items"] == []


async def test_exports_need_reports_view(
    client: AsyncClient,
    db_session: AsyncSession,
    queued: list[uuid.UUID],
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    support = await make_admin(user_factory, db_session, "support")
    body = {"report": "sales", **day_range()}

    anonymous = await client.post(EXPORTS_URL, json=body)
    as_support = await client.post(EXPORTS_URL, json=body, headers=auth_headers(support))
    listed = await client.get(EXPORTS_URL, headers=auth_headers(support))

    assert anonymous.status_code == 401
    assert error_code(as_support) == error_code(listed) == "PERMISSION_DENIED"


@pytest.mark.parametrize(
    ("santim", "etb"), [(0, "0.00"), (5, "0.05"), (35_500, "355.00"), (-1_205, "-12.05")]
)
def test_format_etb_is_exact(santim: int, etb: str) -> None:
    assert service.format_etb(santim) == etb
