"""The admins' parcel desk: the attention queue, the detail's money and photos, failing with a
refund choice and a settlement, goodwill refunds, resolving, courier parcel earnings, the
parcels report."""

from collections.abc import Callable
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.dispatch.geo import CourierGeo
from app.modules.ledger.service import courier_account
from app.modules.parcels.attention import NO_COURIER_ATTENTION_MIN
from app.modules.parcels.codes import CodeKind
from app.modules.parcels.models import ParcelStatus, ParcelStatusHistory
from app.modules.payments.providers import FakeProvider
from app.modules.users.models import User
from tests.modules.parcels.flow.helpers import (
    CANCELLATION_FEE,
    COURIER_URL,
    Assigned,
    accept_through_api,
    add_courier,
    admin_url,
    at,
    code_of,
    courier_url,
    fresh_parcel,
    ledger_of,
    new_parcel,
    paid_parcel,
    photo,
    picked_up,
    refunds_of,
    wrong,
)
from tests.modules.parcels.helpers import ADMIN_PARCELS_URL, error_code

Headers = Callable[[User], dict[str, str]]
UNKNOWN = "01900000-0000-7000-8000-000000000000"
EARNINGS_URL = f"{COURIER_URL}/parcel-earnings"
REPORT_URL = "/api/v1/admin/reports/parcels"


async def queue(
    client: AsyncClient, headers: dict[str, str], **params: str
) -> list[dict[str, object]]:
    response = await client.get(
        ADMIN_PARCELS_URL, params={"needs_attention": "true", **params}, headers=headers
    )
    assert response.status_code == 200, response.text
    items: list[dict[str, object]] = response.json()["items"]
    return items


async def delivered(client: AsyncClient, session: AsyncSession, a: Assigned) -> None:
    code = await picked_up(client, session, a)
    await client.post(courier_url(a.parcel_id, "arrived-at-dropoff"), headers=a.headers)
    done = await client.post(
        courier_url(a.parcel_id, "deliver"), json={"delivery_code": code}, headers=a.headers
    )
    assert done.status_code == 200, done.text


# ---------------------------------------------------------------------------
# The attention queue


async def test_a_parcel_without_a_courier_joins_the_queue_after_15_minutes(
    app: FastAPI,
    client: AsyncClient,
    db_session: AsyncSession,
    headers: dict[str, str],
    fake: FakeProvider,
    admin_headers: dict[str, str],
) -> None:
    parcel_id = await paid_parcel(client, db_session, headers, fake)
    # The history is stamped by the database's clock, not the tests' fixed one.
    since = await db_session.scalar(
        select(ParcelStatusHistory.created_at).where(
            ParcelStatusHistory.parcel_id == parcel_id,
            ParcelStatusHistory.to_status == ParcelStatus.SEARCHING_COURIER,
        )
    )
    assert since is not None

    at(app, since + timedelta(minutes=NO_COURIER_ATTENTION_MIN - 1))
    early = await queue(client, admin_headers)
    at(app, since + timedelta(minutes=NO_COURIER_ATTENTION_MIN + 1))
    late = await queue(client, admin_headers)
    by_kind = await queue(client, admin_headers, attention="no_courier")
    other_kind = await queue(client, admin_headers, attention="refused")

    assert early == []
    (item,) = late
    assert item["id"] == str(parcel_id)
    assert (item["needs_attention"], item["attention"]) == (True, "no_courier")
    assert item["needs_attention_reason"] == "NO_COURIER_FOUND"
    assert [i["id"] for i in by_kind] == [str(parcel_id)]
    assert other_kind == []


async def test_refused_locked_and_unreachable_parcels_are_queued_by_kind(
    client: AsyncClient,
    db_session: AsyncSession,
    headers: dict[str, str],
    fake: FakeProvider,
    geo: CourierGeo,
    auth_headers: Headers,
    admin_headers: dict[str, str],
) -> None:
    riders = 0

    async def assign() -> Assigned:
        nonlocal riders
        parcel_id = await paid_parcel(client, db_session, headers, fake)
        riders += 1  # each new courier is the nearest, so the engine offers it the parcel
        rider = await add_courier(db_session, geo, km=0.6 - 0.15 * riders)
        rider_headers = auth_headers(rider.user)
        await accept_through_api(client, db_session, geo, parcel_id, rider, rider_headers)
        return Assigned(parcel_id, rider, rider_headers)

    refused = await assign()
    await client.post(courier_url(refused.parcel_id, "arrived-at-pickup"), headers=refused.headers)
    response = await client.post(
        courier_url(refused.parcel_id, "refuse"),
        json={"reason": "TOO_LARGE"},
        headers=refused.headers,
    )
    assert response.status_code == 200, response.text

    locked = await assign()
    await client.post(courier_url(locked.parcel_id, "arrived-at-pickup"), headers=locked.headers)
    code = await code_of(db_session, locked.parcel_id, CodeKind.PICKUP)
    key = await photo(db_session, locked.rider.user)
    for _ in range(5):
        await client.post(
            courier_url(locked.parcel_id, "picked-up"),
            json={"pickup_code": wrong(code), "photo_key": key},
            headers=locked.headers,
        )

    unreachable = await assign()
    response = await client.post(
        courier_url(unreachable.parcel_id, "issue"),
        json={"type": "RECIPIENT_UNREACHABLE"},
        headers=unreachable.headers,
    )
    assert response.status_code == 200, response.text

    everything = await queue(client, admin_headers)
    kinds = {
        kind: [i["id"] for i in await queue(client, admin_headers, attention=kind)]
        for kind in ("refused", "code_locked", "recipient_unreachable", "no_courier")
    }

    assert {i["id"]: i["attention"] for i in everything} == {
        str(refused.parcel_id): "refused",
        str(locked.parcel_id): "code_locked",
        str(unreachable.parcel_id): "recipient_unreachable",
    }
    assert [i["id"] for i in everything] == [  # oldest flag first
        str(refused.parcel_id),
        str(locked.parcel_id),
        str(unreachable.parcel_id),
    ]
    assert kinds == {
        "refused": [str(refused.parcel_id)],
        "code_locked": [str(locked.parcel_id)],
        "recipient_unreachable": [str(unreachable.parcel_id)],
        "no_courier": [],
    }
    by_courier = await client.get(
        ADMIN_PARCELS_URL,
        params={"courier_id": str(locked.rider.courier.id)},
        headers=admin_headers,
    )
    assert [i["id"] for i in by_courier.json()["items"]] == [str(locked.parcel_id)]


async def test_the_queue_checks_its_filters_and_who_asks(
    client: AsyncClient, headers: dict[str, str], support_headers: dict[str, str]
) -> None:
    anonymous = await client.get(ADMIN_PARCELS_URL, params={"needs_attention": "true"})
    as_sender = await client.get(
        ADMIN_PARCELS_URL, params={"needs_attention": "true"}, headers=headers
    )
    bad_kind = await client.get(
        ADMIN_PARCELS_URL, params={"attention": "bored"}, headers=support_headers
    )
    as_support = await client.get(
        ADMIN_PARCELS_URL, params={"needs_attention": "true"}, headers=support_headers
    )

    assert anonymous.status_code == 401
    assert as_sender.status_code == 403
    assert bad_kind.status_code == 422
    assert as_support.status_code == 200


# ---------------------------------------------------------------------------
# The detail


async def test_detail_shows_the_courier_photos_money_and_what_can_be_done(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    admin_headers: dict[str, str],
) -> None:
    a = assigned
    await picked_up(client, db_session, a)

    response = await client.get(admin_url(a.parcel_id), headers=admin_headers)

    assert response.status_code == 200, response.text
    body = response.json()
    parcel = await fresh_parcel(db_session, a.parcel_id)
    assert body["courier"]["id"] == str(a.rider.courier.id)
    assert body["courier"]["vehicle_type"] == "motorbike"
    assert body["pickup_photo_key"] == parcel.pickup_photo_key
    assert body["pickup_photo_url"] and parcel.pickup_photo_key in body["pickup_photo_url"]
    assert body["refusal_photo_url"] is None and body["photo_url_expires_in"] > 0
    assert (body["paid_santim"], body["refunded_santim"], body["refundable_santim"]) == (
        parcel.total_santim,
        0,
        parcel.total_santim,
    )
    assert body["refunds"] == [] and body["settlement"] is None
    assert body["allowed_actions"] == ["return", "fail", "refund"]


# ---------------------------------------------------------------------------
# Failing with a refund choice and a settlement


async def test_failing_without_a_full_refund_needs_a_settlement_before_any_money_moves(
    client: AsyncClient,
    db_session: AsyncSession,
    headers: dict[str, str],
    fake: FakeProvider,
    admin_headers: dict[str, str],
) -> None:
    parcel_id = await paid_parcel(client, db_session, headers, fake)
    url = admin_url(parcel_id, "fail")

    unsettled = await client.post(
        url, json={"reason": "Fraud", "refund": "none"}, headers=admin_headers
    )
    no_amount = await client.post(
        url, json={"reason": "Fraud", "refund": "partial"}, headers=admin_headers
    )
    no_courier = await client.post(
        url,
        json={
            "reason": "Fraud",
            "refund": "none",
            "settlement": {"choice": "compensate_courier", "reason": "Rode out"},
        },
        headers=admin_headers,
    )
    too_much = await client.post(
        url,
        json={
            "reason": "Fraud",
            "refund": "partial",
            "amount_santim": 10_000_000,
            "settlement": {"choice": "retain_platform", "reason": "Kept"},
        },
        headers=admin_headers,
    )

    assert unsettled.status_code == 422
    assert error_code(unsettled) == "SETTLEMENT_REQUIRED"
    assert no_amount.status_code == 422
    assert no_courier.status_code == 422
    assert error_code(no_courier) == "SETTLEMENT_NEEDS_COURIER"
    assert too_much.status_code == 409
    assert error_code(too_much) == "REFUND_EXCEEDS_PAYMENT"
    parcel = await fresh_parcel(db_session, parcel_id)
    assert parcel.status.value == "searching_courier"
    assert await refunds_of(db_session, parcel_id) == []


async def test_a_partial_refund_retained_by_the_platform(
    client: AsyncClient,
    db_session: AsyncSession,
    headers: dict[str, str],
    fake: FakeProvider,
    admin_headers: dict[str, str],
) -> None:
    parcel_id = await paid_parcel(client, db_session, headers, fake)
    total = (await fresh_parcel(db_session, parcel_id)).total_santim
    part = total // 3

    response = await client.post(
        admin_url(parcel_id, "fail"),
        json={
            "reason": "Sender broke the rules",
            "refund": "partial",
            "amount_santim": part,
            "settlement": {"choice": "retain_platform", "reason": "Prohibited item"},
        },
        headers=admin_headers,
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "failed"
    assert (body["settlement"], body["settlement_reason"]) == ("retain_platform", "Prohibited item")
    assert (body["refunded_santim"], body["refundable_santim"]) == (part, total - part)
    (refund,) = await refunds_of(db_session, parcel_id)
    assert refund.amount_santim == part
    assert await ledger_of(db_session, parcel_id) == {
        "payment_gateway": -(total - part),
        "platform": total - part,
    }
    audit = await db_session.scalar(select(AuditLog).where(AuditLog.action == "parcel.fail"))
    assert audit is not None and audit.entity_id == parcel_id


async def test_no_refund_compensates_the_courier_out_of_the_kept_money(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    admin_headers: dict[str, str],
) -> None:
    a = assigned
    await picked_up(client, db_session, a)
    parcel = await fresh_parcel(db_session, a.parcel_id)

    response = await client.post(
        admin_url(a.parcel_id, "fail"),
        json={
            "reason": "Sender gone",
            "refund": "none",
            "settlement": {"choice": "compensate_courier", "reason": "Courier rode both ways"},
        },
        headers=admin_headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["settlement"] == "compensate_courier"
    assert await refunds_of(db_session, a.parcel_id) == []
    assert await ledger_of(db_session, a.parcel_id) == {
        "payment_gateway": -parcel.total_santim,
        courier_account(a.rider.courier.id): parcel.courier_earning_santim,
        "platform": parcel.total_santim - parcel.courier_earning_santim,
    }


# ---------------------------------------------------------------------------
# Goodwill refunds


async def test_a_goodwill_refund_after_delivery_is_paid_by_the_platform_once(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    admin_headers: dict[str, str],
) -> None:
    a = assigned
    await delivered(client, db_session, a)
    parcel = await fresh_parcel(db_session, a.parcel_id)
    goodwill = parcel.total_santim // 4
    body = {"amount_santim": goodwill, "reason": "Late delivery"}
    keyed = {**admin_headers, "Idempotency-Key": "goodwill-1"}

    first = await client.post(admin_url(a.parcel_id, "refund"), json=body, headers=keyed)
    replay = await client.post(admin_url(a.parcel_id, "refund"), json=body, headers=keyed)

    assert first.status_code == 200, first.text
    assert replay.status_code == 200, replay.text
    assert first.json()["status"] == "delivered"
    assert first.json()["refunded_santim"] == goodwill
    (refund,) = await refunds_of(db_session, a.parcel_id)
    assert refund.amount_santim == goodwill
    assert await ledger_of(db_session, a.parcel_id) == {
        "payment_gateway": -(parcel.total_santim - goodwill),
        courier_account(a.rider.courier.id): parcel.courier_earning_santim,
        "platform": parcel.total_santim - parcel.courier_earning_santim - goodwill,
    }
    audit = await db_session.scalar(select(AuditLog).where(AuditLog.action == "parcel.refund"))
    assert audit is not None and audit.entity_id == a.parcel_id


async def test_goodwill_refunds_stop_at_what_was_paid(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    admin_headers: dict[str, str],
    support_headers: dict[str, str],
) -> None:
    a = assigned
    total = (await fresh_parcel(db_session, a.parcel_id)).total_santim
    url = admin_url(a.parcel_id, "refund")

    def keyed(key: str, base: dict[str, str] = admin_headers) -> dict[str, str]:
        return {**base, "Idempotency-Key": key}

    no_key = await client.post(url, json={"reason": "x"}, headers=admin_headers)
    forbidden = await client.post(url, json={"reason": "x"}, headers=keyed("k0", support_headers))
    invalid = await client.post(url, json={"amount_santim": 0, "reason": "x"}, headers=keyed("k1"))
    too_much = await client.post(
        url, json={"amount_santim": total + 1, "reason": "x"}, headers=keyed("k2")
    )
    missing = await client.post(
        admin_url(UNKNOWN, "refund"), json={"reason": "x"}, headers=keyed("k3")
    )
    everything = await client.post(url, json={"reason": "Sorry"}, headers=keyed("k4"))
    nothing_left = await client.post(url, json={"reason": "Again"}, headers=keyed("k5"))

    assert no_key.status_code == 422
    assert forbidden.status_code == 403
    assert invalid.status_code == 422
    assert too_much.status_code == 409
    assert error_code(too_much) == "REFUND_EXCEEDS_PAYMENT"
    assert missing.status_code == 404
    assert everything.status_code == 200, everything.text
    assert everything.json()["refundable_santim"] == 0
    assert "refund" not in everything.json()["allowed_actions"]
    assert nothing_left.status_code == 409
    assert error_code(nothing_left) == "PARCEL_NOT_REFUNDABLE"


async def test_an_unpaid_parcel_cannot_be_refunded(
    client: AsyncClient,
    headers: dict[str, str],
    admin_headers: dict[str, str],
) -> None:
    parcel_id = await new_parcel(client, headers)

    response = await client.post(
        admin_url(parcel_id, "refund"),
        json={"reason": "x"},
        headers={**admin_headers, "Idempotency-Key": "unpaid"},
    )

    assert response.status_code == 409
    assert error_code(response) == "PARCEL_NOT_REFUNDABLE"


# ---------------------------------------------------------------------------
# Resolving a flag


async def test_resolve_clears_the_flag_and_is_audited(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    admin_headers: dict[str, str],
    support_headers: dict[str, str],
) -> None:
    a = assigned
    url = admin_url(a.parcel_id, "resolve")
    not_flagged = await client.post(url, json={"reason": "x"}, headers=admin_headers)
    await client.post(
        courier_url(a.parcel_id, "issue"), json={"type": "WRONG_LOCATION"}, headers=a.headers
    )

    forbidden = await client.post(url, json={"reason": "x"}, headers=support_headers)
    invalid = await client.post(url, json={}, headers=admin_headers)
    missing = await client.post(
        admin_url(UNKNOWN, "resolve"), json={"reason": "x"}, headers=admin_headers
    )
    response = await client.post(url, json={"reason": "Called the sender"}, headers=admin_headers)

    assert not_flagged.status_code == 409
    assert error_code(not_flagged) == "PARCEL_NOT_FLAGGED"
    assert forbidden.status_code == 403
    assert invalid.status_code == 422
    assert missing.status_code == 404
    assert response.status_code == 200, response.text
    assert response.json()["needs_attention"] is False
    assert response.json()["status"] == "courier_assigned"
    assert await queue(client, admin_headers) == []
    audit = await db_session.scalar(select(AuditLog).where(AuditLog.action == "parcel.resolve"))
    assert audit is not None and audit.entity_id == a.parcel_id


# ---------------------------------------------------------------------------
# The courier's side


async def test_the_courier_sees_the_wait_since_arriving(
    client: AsyncClient, assigned: Assigned
) -> None:
    a = assigned
    before = await client.get(f"{COURIER_URL}/parcels/current", headers=a.headers)
    arrived = await client.post(courier_url(a.parcel_id, "arrived-at-pickup"), headers=a.headers)

    assert before.json()["wait_started_at"] is None
    assert arrived.status_code == 200, arrived.text
    assert arrived.json()["wait_started_at"] is not None
    assert arrived.json()["free_wait_min"] == 10


async def test_parcel_earnings_list_parcels_and_cancellation_fees(
    client: AsyncClient,
    db_session: AsyncSession,
    headers: dict[str, str],
    fake: FakeProvider,
    geo: CourierGeo,
    auth_headers: Headers,
) -> None:
    rider = await add_courier(db_session, geo)
    rider_headers = auth_headers(rider.user)
    first = await paid_parcel(client, db_session, headers, fake)
    await accept_through_api(client, db_session, geo, first, rider, rider_headers)
    await delivered(client, db_session, Assigned(first, rider, rider_headers))
    second = await paid_parcel(client, db_session, headers, fake)
    await accept_through_api(client, db_session, geo, second, rider, rider_headers)
    await client.post(courier_url(second, "arrived-at-pickup"), headers=rider_headers)
    await client.post(
        courier_url(second, "refuse"), json={"reason": "SENDER_ABSENT"}, headers=rider_headers
    )

    response = await client.get(EARNINGS_URL, headers=rider_headers)
    anonymous = await client.get(EARNINGS_URL)
    as_sender = await client.get(EARNINGS_URL, headers=headers)
    bad_page = await client.get(EARNINGS_URL, params={"page": 0}, headers=rider_headers)

    assert response.status_code == 200, response.text
    items = response.json()["items"]
    earning = (await fresh_parcel(db_session, first)).courier_earning_santim
    assert sorted(
        (i["parcel_id"], i["kind"], i["outcome"], i["amount_santim"]) for i in items
    ) == sorted(
        [
            (str(first), "parcel", "delivered", earning),
            (str(second), "cancellation_fee", "refused_at_pickup", CANCELLATION_FEE),
        ]
    )
    assert anonymous.status_code == 401
    assert as_sender.status_code == 403
    assert bad_page.status_code == 422


# ---------------------------------------------------------------------------
# The parcels report


def report_range() -> dict[str, str]:
    """Parcels are created at the database's clock (not the tests' fixed one); days are local."""
    today = datetime.now(ZoneInfo("Africa/Addis_Ababa")).date()
    return {"from_date": (today - timedelta(days=60)).isoformat(), "to_date": today.isoformat()}


async def test_the_parcels_report_counts_outcomes_and_money(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    headers: dict[str, str],
    fake: FakeProvider,
    admin_headers: dict[str, str],
) -> None:
    await delivered(client, db_session, assigned)
    failed = await paid_parcel(client, db_session, headers, fake)
    await client.post(admin_url(failed, "fail"), json={"reason": "Fraud"}, headers=admin_headers)

    response = await client.get(
        REPORT_URL, params={**report_range(), "granularity": "month"}, headers=admin_headers
    )

    assert response.status_code == 200, response.text
    totals = response.json()["totals"]
    parcel = await fresh_parcel(db_session, assigned.parcel_id)
    assert {k: v for k, v in totals.items() if k != "period_start"} == {
        "paid_parcels": 2,
        "delivered_parcels": 1,
        "returned_parcels": 0,
        "cancelled_parcels": 0,
        "refused_parcels": 0,
        "failed_parcels": 1,
        "revenue_santim": parcel.total_santim,
        "commission_santim": parcel.commission_santim,
        "courier_earning_santim": parcel.courier_earning_santim,
        "cancellation_fee_santim": 0,
    }


@pytest.mark.parametrize("granularity", ["day", "decade"])
async def test_the_parcels_report_checks_its_input_and_who_asks(
    client: AsyncClient,
    headers: dict[str, str],
    support_headers: dict[str, str],
    admin_headers: dict[str, str],
    granularity: str,
) -> None:
    params = {**report_range(), "granularity": granularity}

    anonymous = await client.get(REPORT_URL, params=params)
    as_sender = await client.get(REPORT_URL, params=params, headers=headers)
    as_support = await client.get(REPORT_URL, params=params, headers=support_headers)
    as_admin = await client.get(REPORT_URL, params=params, headers=admin_headers)

    assert anonymous.status_code == 401
    assert as_sender.status_code == 403
    assert as_support.status_code == 403
    assert as_admin.status_code == (200 if granularity == "day" else 422)
