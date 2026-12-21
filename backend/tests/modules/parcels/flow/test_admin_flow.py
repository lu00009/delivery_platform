"""Admins on a parcel in progress: detail, return to sender, fail, reassign."""

from collections.abc import Callable

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.couriers.models import VehicleType
from app.modules.dispatch.geo import CourierGeo
from app.modules.ledger.service import courier_account
from app.modules.parcels.codes import CodeKind
from app.modules.parcels.models import ParcelStatus
from app.modules.payments.providers import FakeProvider
from app.modules.users.models import User
from tests.modules.parcels.flow.helpers import (
    CURRENT_PARCEL_URL,
    RETURN_FEE_BPS,
    Assigned,
    add_courier,
    admin_url,
    code_of,
    courier_url,
    fresh_parcel,
    ledger_of,
    paid_parcel,
    picked_up,
    refunds_of,
    statuses,
)
from tests.modules.parcels.helpers import PARCELS_URL, error_code

Headers = Callable[[User], dict[str, str]]
S = ParcelStatus
UNKNOWN = "01900000-0000-7000-8000-000000000000"


async def test_detail_needs_orders_view_and_an_existing_parcel(
    client: AsyncClient,
    assigned: Assigned,
    headers: dict[str, str],
    admin_headers: dict[str, str],
    support_headers: dict[str, str],
) -> None:
    ok = await client.get(admin_url(assigned.parcel_id), headers=support_headers)
    anonymous = await client.get(admin_url(assigned.parcel_id))
    as_sender = await client.get(admin_url(assigned.parcel_id), headers=headers)
    missing = await client.get(admin_url(UNKNOWN), headers=admin_headers)
    bad_id = await client.get(admin_url("not-a-uuid"), headers=admin_headers)

    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["courier_id"] == str(assigned.rider.courier.id)
    assert body["pickup_code"] and body["waits"] == [] and body["issues"] == []
    assert anonymous.status_code == 401
    assert as_sender.status_code == 403
    assert missing.status_code == 404
    assert bad_id.status_code == 422


async def test_return_to_sender_with_a_new_code_and_the_fee_recorded(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    headers: dict[str, str],
    admin_headers: dict[str, str],
) -> None:
    a = assigned
    recipient_code = await picked_up(client, db_session, a)

    response = await client.post(
        admin_url(a.parcel_id, "return"),
        json={"reason": "Recipient refused"},
        headers=admin_headers,
    )

    assert response.status_code == 200, response.text
    parcel = await fresh_parcel(db_session, a.parcel_id)
    fee = parcel.total_santim * RETURN_FEE_BPS // 10_000
    assert response.json()["return_fee_santim"] == fee
    assert (parcel.status, parcel.courier_id) == (S.RETURNING, a.rider.courier.id)
    return_code = await code_of(db_session, a.parcel_id, CodeKind.DELIVERY)
    assert parcel.delivery_code_attempts == 0
    sender_view = (await client.get(f"{PARCELS_URL}/{a.parcel_id}", headers=headers)).json()
    assert sender_view["return_code"] == return_code
    current = await client.get(CURRENT_PARCEL_URL, headers=a.headers)
    assert current.json()["current_step"] == "return_to_sender"  # the same courier keeps it
    back = await client.post(courier_url(a.parcel_id, "arrived-at-dropoff"), headers=a.headers)
    assert back.status_code == 200, back.text
    assert back.json()["current_step"] == "return_to_sender"
    if return_code != recipient_code:  # the recipient's code no longer works
        old = await client.post(
            courier_url(a.parcel_id, "deliver"),
            json={"delivery_code": recipient_code},
            headers=a.headers,
        )
        assert old.status_code == 422

    done = await client.post(
        courier_url(a.parcel_id, "deliver"), json={"delivery_code": return_code}, headers=a.headers
    )

    assert done.status_code == 200, done.text
    assert done.json()["status"] == "returned"
    assert (await statuses(db_session, a.parcel_id))[-2:] == ["returning", "returned"]
    parcel = await fresh_parcel(db_session, a.parcel_id)
    # The return fee is recorded only: the courier earns as for a delivery.
    assert await ledger_of(db_session, a.parcel_id) == {
        "payment_gateway": -parcel.total_santim,
        courier_account(a.rider.courier.id): parcel.courier_earning_santim,
        "platform": parcel.total_santim - parcel.courier_earning_santim,
    }
    audit = await db_session.scalar(select(AuditLog).where(AuditLog.action == "parcel.return"))
    assert audit is not None and audit.entity_id == a.parcel_id


async def test_return_only_while_carrying_and_with_orders_manage(
    client: AsyncClient,
    assigned: Assigned,
    admin_headers: dict[str, str],
    support_headers: dict[str, str],
) -> None:
    body = {"reason": "Why not"}
    too_early = await client.post(
        admin_url(assigned.parcel_id, "return"), json=body, headers=admin_headers
    )
    forbidden = await client.post(
        admin_url(assigned.parcel_id, "return"), json=body, headers=support_headers
    )
    invalid = await client.post(
        admin_url(assigned.parcel_id, "return"), json={}, headers=admin_headers
    )
    missing = await client.post(admin_url(UNKNOWN, "return"), json=body, headers=admin_headers)

    assert too_early.status_code == 409
    assert error_code(too_early) == "PARCEL_RETURN_NOT_ALLOWED"
    assert forbidden.status_code == 403
    assert invalid.status_code == 422
    assert missing.status_code == 404


async def test_failing_a_carried_parcel_refunds_the_sender_and_still_pays_the_courier(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    admin_headers: dict[str, str],
) -> None:
    a = assigned
    await picked_up(client, db_session, a)

    response = await client.post(
        admin_url(a.parcel_id, "fail"), json={"reason": "Parcel lost"}, headers=admin_headers
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "failed"
    parcel = await fresh_parcel(db_session, a.parcel_id)
    (refund,) = await refunds_of(db_session, a.parcel_id)
    assert refund.amount_santim == parcel.total_santim
    assert await ledger_of(db_session, a.parcel_id) == {
        courier_account(a.rider.courier.id): parcel.courier_earning_santim,
        "platform": -parcel.courier_earning_santim,
    }
    await db_session.refresh(a.rider.courier)
    assert a.rider.courier.current_order_count == 0


async def test_failing_before_pickup_refunds_in_full_and_pays_no_courier(
    client: AsyncClient,
    db_session: AsyncSession,
    headers: dict[str, str],
    fake: FakeProvider,
    admin_headers: dict[str, str],
    support_headers: dict[str, str],
) -> None:
    parcel_id = await paid_parcel(client, db_session, headers, fake)

    forbidden = await client.post(
        admin_url(parcel_id, "fail"), json={"reason": "Fraud"}, headers=support_headers
    )
    response = await client.post(
        admin_url(parcel_id, "fail"), json={"reason": "Fraud"}, headers=admin_headers
    )
    again = await client.post(
        admin_url(parcel_id, "fail"), json={"reason": "Fraud"}, headers=admin_headers
    )

    assert forbidden.status_code == 403
    assert response.status_code == 200, response.text
    assert await ledger_of(db_session, parcel_id) == {}
    assert again.status_code == 409
    assert error_code(again) == "INVALID_PARCEL_TRANSITION"


async def test_reassign_to_a_courier_whose_vehicle_fits(
    client: AsyncClient,
    db_session: AsyncSession,
    headers: dict[str, str],
    fake: FakeProvider,
    geo: CourierGeo,
    admin_headers: dict[str, str],
    auth_headers: Headers,
) -> None:
    parcel_id = await paid_parcel(client, db_session, headers, fake, size="large")
    bicycle = await add_courier(db_session, geo, vehicle=VehicleType.BICYCLE, km=0.2)
    car = await add_courier(db_session, geo, vehicle=VehicleType.CAR, km=1)
    url = admin_url(parcel_id, "reassign")

    unfit = await client.post(
        url,
        json={"courier_id": str(bicycle.courier.id), "reason": "Nearest"},
        headers=admin_headers,
    )
    fits = await client.post(
        url, json={"courier_id": str(car.courier.id), "reason": "Has a car"}, headers=admin_headers
    )

    assert unfit.status_code == 409
    assert error_code(unfit) == "COURIER_NOT_AVAILABLE"
    assert "allowed_vehicle_types" in unfit.json()["error"]["details"]
    assert fits.status_code == 200, fits.text
    parcel = await fresh_parcel(db_session, parcel_id)
    assert (parcel.status, parcel.courier_id) == (S.COURIER_ASSIGNED, car.courier.id)
    current = await client.get(CURRENT_PARCEL_URL, headers=auth_headers(car.user))
    assert current.status_code == 200


async def test_reassign_without_a_courier_searches_again_and_frees_the_courier(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    admin_headers: dict[str, str],
) -> None:
    response = await client.post(
        admin_url(assigned.parcel_id, "reassign"),
        json={"courier_id": None, "reason": "Courier stuck"},
        headers=admin_headers,
    )

    assert response.status_code == 200, response.text
    parcel = await fresh_parcel(db_session, assigned.parcel_id)
    assert (parcel.status, parcel.courier_id) == (S.SEARCHING_COURIER, None)
    gone = await client.post(
        courier_url(assigned.parcel_id, "arrived-at-pickup"), headers=assigned.headers
    )
    assert gone.status_code == 404


async def test_no_reassign_after_pickup(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    admin_headers: dict[str, str],
    support_headers: dict[str, str],
) -> None:
    await picked_up(client, db_session, assigned)
    url = admin_url(assigned.parcel_id, "reassign")

    late = await client.post(url, json={"courier_id": None, "reason": "x"}, headers=admin_headers)
    forbidden = await client.post(
        url, json={"courier_id": None, "reason": "x"}, headers=support_headers
    )

    assert late.status_code == 409
    assert error_code(late) == "REASSIGN_NOT_ALLOWED"
    assert forbidden.status_code == 403
