"""The courier's trip: every step, both code lockouts, refusal, waits and issues."""

from collections.abc import Callable

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.modules.couriers.models import Courier
from app.modules.dispatch.geo import CourierGeo
from app.modules.ledger.service import courier_account, customer_account
from app.modules.parcels import event_types as parcel_events
from app.modules.parcels import service as parcels_service
from app.modules.parcels.codes import CodeKind
from app.modules.parcels.models import ParcelStatus, RefusalReason
from app.modules.uploads.models import UploadPurpose
from app.modules.users.models import User
from tests.modules.couriers.helpers import confirmed_upload
from tests.modules.parcels.flow.helpers import (
    CANCELLATION_FEE,
    CURRENT_PARCEL_URL,
    FREE_WAIT_MIN,
    WAIT_FEE_PER_MIN,
    Assigned,
    add_courier,
    admin_url,
    at,
    code_of,
    courier_url,
    event_types,
    fresh_parcel,
    ledger_of,
    minutes_later,
    photo,
    picked_up,
    refunds_of,
    statuses,
    wrong,
)
from tests.modules.parcels.helpers import PARCELS_URL, error_code

Headers = Callable[[User], dict[str, str]]
S = ParcelStatus


async def _courier(session: AsyncSession, a: Assigned) -> Courier:
    await session.refresh(a.rider.courier)
    return a.rider.courier


async def test_the_whole_trip_delivers_and_pays_the_courier(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    sender: User,
    headers: dict[str, str],
) -> None:
    a = assigned
    arrived = await client.post(courier_url(a.parcel_id, "arrived-at-pickup"), headers=a.headers)
    assert arrived.status_code == 200, arrived.text
    assert (arrived.json()["status"], arrived.json()["current_step"]) == (
        "courier_at_pickup",
        "pick_up",
    )
    before = await fresh_parcel(db_session, a.parcel_id)
    assert before.delivery_code_hash is None
    key = await photo(db_session, a.rider.user)

    taken = await client.post(
        courier_url(a.parcel_id, "picked-up"),
        json={
            "pickup_code": await code_of(db_session, a.parcel_id, CodeKind.PICKUP),
            "photo_key": key,
        },
        headers=a.headers,
    )

    assert taken.status_code == 200, taken.text
    assert (taken.json()["status"], taken.json()["current_step"]) == (
        "on_the_way",
        "go_to_dropoff",
    )
    parcel = await fresh_parcel(db_session, a.parcel_id)
    assert parcel.pickup_photo_key == key
    delivery_code = await code_of(db_session, a.parcel_id, CodeKind.DELIVERY)
    # The sender never sees the recipient's code.
    sender_view = (await client.get(f"{PARCELS_URL}/{a.parcel_id}", headers=headers)).json()
    assert delivery_code not in (sender_view["pickup_code"], sender_view["return_code"])

    at_dropoff = await client.post(
        courier_url(a.parcel_id, "arrived-at-dropoff"), headers=a.headers
    )
    assert at_dropoff.status_code == 200, at_dropoff.text
    assert at_dropoff.json()["current_step"] == "hand_over"

    done = await client.post(
        courier_url(a.parcel_id, "deliver"),
        json={"delivery_code": delivery_code},
        headers=a.headers,
    )

    assert done.status_code == 200, done.text
    assert done.json()["status"] == "delivered"
    assert await statuses(db_session, a.parcel_id) == [
        "pending_payment",
        "searching_courier",
        "courier_assigned",
        "courier_at_pickup",
        "picked_up",
        "on_the_way",
        "at_dropoff",
        "delivered",
    ]
    parcel = await fresh_parcel(db_session, a.parcel_id)
    assert await ledger_of(db_session, a.parcel_id) == {
        "payment_gateway": -parcel.total_santim,
        courier_account(a.rider.courier.id): parcel.courier_earning_santim,
        "platform": parcel.total_santim - parcel.courier_earning_santim,
    }
    assert customer_account(sender.id) not in await ledger_of(db_session, a.parcel_id)
    assert (await _courier(db_session, a)).current_order_count == 0
    no_parcel = await client.get(CURRENT_PARCEL_URL, headers=a.headers)
    assert no_parcel.status_code == 204


async def test_dropoff_before_pickup_is_refused(client: AsyncClient, assigned: Assigned) -> None:
    response = await client.post(
        courier_url(assigned.parcel_id, "arrived-at-dropoff"), headers=assigned.headers
    )

    assert response.status_code == 409
    assert error_code(response) == "INVALID_PARCEL_TRANSITION"


async def test_picked_up_needs_a_photo_of_the_right_kind(
    client: AsyncClient, db_session: AsyncSession, assigned: Assigned
) -> None:
    a = assigned
    await client.post(courier_url(a.parcel_id, "arrived-at-pickup"), headers=a.headers)
    code = await code_of(db_session, a.parcel_id, CodeKind.PICKUP)
    url = courier_url(a.parcel_id, "picked-up")

    missing = await client.post(url, json={"pickup_code": code}, headers=a.headers)
    other_kind = await client.post(
        url,
        json={
            "pickup_code": code,
            "photo_key": await confirmed_upload(db_session, a.rider.user),
        },
        headers=a.headers,
    )

    assert missing.status_code == 422
    assert error_code(missing) == "VALIDATION_FAILED"
    assert other_kind.status_code == 422
    assert error_code(other_kind) == "UPLOAD_PURPOSE_MISMATCH"
    assert (await fresh_parcel(db_session, a.parcel_id)).status == S.COURIER_AT_PICKUP


async def test_courier_steps_check_auth_role_and_ownership(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    headers: dict[str, str],
    geo: CourierGeo,
    auth_headers: Headers,
) -> None:
    url = courier_url(assigned.parcel_id, "arrived-at-pickup")
    other = await add_courier(db_session, geo, km=3)

    anonymous = await client.post(url)
    as_sender = await client.post(url, headers=headers)
    as_other = await client.post(url, headers=auth_headers(other.user))
    unknown = await client.post(
        courier_url("01900000-0000-7000-8000-000000000000", "arrived-at-pickup"),
        headers=assigned.headers,
    )

    assert anonymous.status_code == 401
    assert as_sender.status_code == 403
    assert as_other.status_code == 404
    assert error_code(as_other) == "PARCEL_NOT_FOUND"
    assert unknown.status_code == 404
    assert (await fresh_parcel(db_session, assigned.parcel_id)).status == S.COURIER_ASSIGNED


async def test_five_wrong_pickup_codes_lock_until_an_admin_unlocks(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    admin_headers: dict[str, str],
    support_headers: dict[str, str],
) -> None:
    a = assigned
    await client.post(courier_url(a.parcel_id, "arrived-at-pickup"), headers=a.headers)
    code = await code_of(db_session, a.parcel_id, CodeKind.PICKUP)
    key = await photo(db_session, a.rider.user)
    url = courier_url(a.parcel_id, "picked-up")

    answers = [
        await client.post(
            url, json={"pickup_code": wrong(code), "photo_key": key}, headers=a.headers
        )
        for _ in range(5)
    ]

    assert [r.status_code for r in answers] == [422, 422, 422, 422, 409]
    assert [r.json()["error"]["details"].get("attempts_left") for r in answers[:4]] == [4, 3, 2, 1]
    assert error_code(answers[0]) == "INVALID_PARCEL_CODE"
    assert error_code(answers[4]) == "PARCEL_CODE_LOCKED"
    parcel = await fresh_parcel(db_session, a.parcel_id)
    assert parcel.pickup_code_attempts == 5
    assert (parcel.needs_attention, parcel.needs_attention_reason) == (True, "PICKUP_CODE_LOCKED")
    assert parcel_events.NEEDS_ATTENTION in await event_types(db_session, a.parcel_id)
    # Locked: even the right code is refused.
    right = await client.post(url, json={"pickup_code": code, "photo_key": key}, headers=a.headers)
    assert right.status_code == 409

    forbidden = await client.post(
        admin_url(a.parcel_id, "unlock-otp"), json={"reason": "Called"}, headers=support_headers
    )
    unlocked = await client.post(
        admin_url(a.parcel_id, "unlock-otp"),
        json={"reason": "Sender confirmed by phone"},
        headers=admin_headers,
    )

    assert forbidden.status_code == 403
    assert unlocked.status_code == 200, unlocked.text
    assert unlocked.json()["pickup_code_attempts"] == 0
    assert unlocked.json()["needs_attention"] is False
    again = await client.post(url, json={"pickup_code": code, "photo_key": key}, headers=a.headers)
    assert again.status_code == 200, again.text
    assert again.json()["status"] == "on_the_way"


async def test_five_wrong_delivery_codes_lock_the_delivery(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    admin_headers: dict[str, str],
) -> None:
    a = assigned
    code = await picked_up(client, db_session, a)
    await client.post(courier_url(a.parcel_id, "arrived-at-dropoff"), headers=a.headers)
    url = courier_url(a.parcel_id, "deliver")

    answers = [
        await client.post(url, json={"delivery_code": wrong(code)}, headers=a.headers)
        for _ in range(5)
    ]

    assert [r.status_code for r in answers] == [422, 422, 422, 422, 409]
    parcel = await fresh_parcel(db_session, a.parcel_id)
    assert parcel.delivery_code_attempts == 5
    assert parcel.needs_attention_reason == "DELIVERY_CODE_LOCKED"
    assert parcel.status == S.AT_DROPOFF
    locked = await client.post(url, json={"delivery_code": code}, headers=a.headers)
    assert locked.status_code == 409

    unlocked = await client.post(
        admin_url(a.parcel_id, "unlock-otp"), json={"reason": "Recipient ID"}, headers=admin_headers
    )
    assert unlocked.status_code == 200, unlocked.text
    done = await client.post(url, json={"delivery_code": code}, headers=a.headers)
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "delivered"


async def test_unlock_when_nothing_is_locked_is_a_conflict(
    client: AsyncClient, assigned: Assigned, admin_headers: dict[str, str]
) -> None:
    response = await client.post(
        admin_url(assigned.parcel_id, "unlock-otp"), json={"reason": "x"}, headers=admin_headers
    )
    unknown = await client.post(
        admin_url("01900000-0000-7000-8000-000000000000", "unlock-otp"),
        json={"reason": "x"},
        headers=admin_headers,
    )

    assert response.status_code == 409
    assert error_code(response) == "PARCEL_CODE_NOT_LOCKED"
    assert unknown.status_code == 404


async def test_refusal_refunds_the_sender_minus_the_fee_the_courier_keeps(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    sender: User,
    headers: dict[str, str],
) -> None:
    a = assigned
    await client.post(courier_url(a.parcel_id, "arrived-at-pickup"), headers=a.headers)
    key = await photo(db_session, a.rider.user)

    response = await client.post(
        courier_url(a.parcel_id, "refuse"),
        json={"reason": "PROHIBITED", "photo_key": key},
        headers=a.headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "refused_at_pickup"
    parcel = await fresh_parcel(db_session, a.parcel_id)
    assert parcel.refusal_reason == RefusalReason.PROHIBITED
    assert parcel.refusal_photo_key == key
    assert parcel.cancellation_fee_santim == CANCELLATION_FEE
    (refund,) = await refunds_of(db_session, a.parcel_id)
    assert refund.amount_santim == parcel.total_santim - CANCELLATION_FEE
    assert await ledger_of(db_session, a.parcel_id) == {
        "payment_gateway": -CANCELLATION_FEE,
        courier_account(a.rider.courier.id): CANCELLATION_FEE,
    }
    assert (await _courier(db_session, a)).current_order_count == 0
    sender_view = (await client.get(f"{PARCELS_URL}/{a.parcel_id}", headers=headers)).json()
    assert sender_view["refusal_reason"] == "PROHIBITED"
    assert sender_view["cancellation_fee_santim"] == CANCELLATION_FEE


async def test_refusal_needs_a_known_reason_and_the_pickup_point(
    client: AsyncClient, db_session: AsyncSession, assigned: Assigned
) -> None:
    a = assigned
    url = courier_url(a.parcel_id, "refuse")

    too_early = await client.post(url, json={"reason": "TOO_LARGE"}, headers=a.headers)
    await client.post(courier_url(a.parcel_id, "arrived-at-pickup"), headers=a.headers)
    unknown = await client.post(url, json={"reason": "BORED"}, headers=a.headers)

    assert too_early.status_code == 409
    assert unknown.status_code == 422
    assert (await fresh_parcel(db_session, a.parcel_id)).status == S.COURIER_AT_PICKUP


async def test_waits_beyond_the_free_minutes_are_recorded_not_charged(
    app: FastAPI,
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    admin_headers: dict[str, str],
) -> None:
    a = assigned
    await client.post(courier_url(a.parcel_id, "arrived-at-pickup"), headers=a.headers)
    at(app, minutes_later(FREE_WAIT_MIN + 7.5))  # 17 whole minutes: 7 beyond the free 10
    code = await picked_up_now(client, db_session, a)
    await client.post(courier_url(a.parcel_id, "arrived-at-dropoff"), headers=a.headers)
    at(app, minutes_later(FREE_WAIT_MIN + 7.5 + 4))  # within the free minutes
    await client.post(
        courier_url(a.parcel_id, "deliver"), json={"delivery_code": code}, headers=a.headers
    )

    response = await client.get(admin_url(a.parcel_id), headers=admin_headers)

    assert response.status_code == 200, response.text
    body = response.json()
    pickup, dropoff = body["waits"]
    assert (pickup["stop"], pickup["extra_min"], pickup["wait_fee_santim"]) == (
        "pickup",
        7,
        7 * WAIT_FEE_PER_MIN,
    )
    assert (dropoff["stop"], dropoff["extra_min"], dropoff["wait_fee_santim"]) == (
        "dropoff",
        0,
        0,
    )
    assert body["wait_fee_total_santim"] == 7 * WAIT_FEE_PER_MIN
    # Not charged: the sender paid the quoted price only.
    parcel = await fresh_parcel(db_session, a.parcel_id)
    assert (await ledger_of(db_session, a.parcel_id))["payment_gateway"] == -parcel.total_santim


async def picked_up_now(client: AsyncClient, session: AsyncSession, a: Assigned) -> str:
    response = await client.post(
        courier_url(a.parcel_id, "picked-up"),
        json={
            "pickup_code": await code_of(session, a.parcel_id, CodeKind.PICKUP),
            "photo_key": await photo(session, a.rider.user),
        },
        headers=a.headers,
    )
    assert response.status_code == 200, response.text
    return await code_of(session, a.parcel_id, CodeKind.DELIVERY)


async def test_an_issue_flags_the_parcel_for_an_admin(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    admin_headers: dict[str, str],
) -> None:
    a = assigned
    url = courier_url(a.parcel_id, "issue")

    response = await client.post(
        url, json={"type": "SENDER_UNREACHABLE", "note": "No answer"}, headers=a.headers
    )
    invalid = await client.post(url, json={"type": "ALIENS"}, headers=a.headers)

    assert response.status_code == 200, response.text
    assert response.json()["type"] == "SENDER_UNREACHABLE"
    assert invalid.status_code == 422
    parcel = await fresh_parcel(db_session, a.parcel_id)
    assert parcel.status == S.COURIER_ASSIGNED  # unchanged
    assert (parcel.needs_attention, parcel.needs_attention_reason) == (True, "SENDER_UNREACHABLE")
    detail = (await client.get(admin_url(a.parcel_id), headers=admin_headers)).json()
    assert [i["type"] for i in detail["issues"]] == ["SENDER_UNREACHABLE"]


async def test_the_photo_must_be_the_couriers_own(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    sender: User,
) -> None:
    a = assigned
    await client.post(courier_url(a.parcel_id, "arrived-at-pickup"), headers=a.headers)
    someone_elses = await confirmed_upload(
        db_session, sender, purpose=UploadPurpose.PARCEL_COURIER_PHOTO
    )

    response = await client.post(
        courier_url(a.parcel_id, "picked-up"),
        json={
            "pickup_code": await code_of(db_session, a.parcel_id, CodeKind.PICKUP),
            "photo_key": someone_elses,
        },
        headers=a.headers,
    )

    assert response.status_code == 404
    assert error_code(response) == "UPLOAD_NOT_FOUND"


async def test_courier_sees_the_senders_photos_and_declared_value(
    client: AsyncClient, db_session: AsyncSession, assigned: Assigned
) -> None:
    a = assigned
    parcel = await fresh_parcel(db_session, a.parcel_id)
    parcel.photo_keys = ["parcel-photos/one.jpg", "parcel-photos/two.jpg"]
    await db_session.flush()

    current = await client.get(CURRENT_PARCEL_URL, headers=a.headers)
    arrived = await client.post(courier_url(a.parcel_id, "arrived-at-pickup"), headers=a.headers)

    for response in (current, arrived):
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["declared_value_santim"] == parcel.declared_value_santim
        assert len(body["photo_urls"]) == 2
        assert all("one.jpg" in u or "two.jpg" in u for u in body["photo_urls"])
        assert body["photo_url_expires_in"] > 0


async def test_no_sender_photos_is_an_empty_list(client: AsyncClient, assigned: Assigned) -> None:
    response = await client.get(CURRENT_PARCEL_URL, headers=assigned.headers)

    assert response.status_code == 200, response.text
    assert response.json()["photo_urls"] == []


async def test_test_servers_show_the_sender_the_recipients_code(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    headers: dict[str, str],
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        parcels_service, "get_settings", lambda: settings.model_copy(update={"otp_show_code": True})
    )
    url = f"{PARCELS_URL}/{assigned.parcel_id}"
    before = (await client.get(url, headers=headers)).json()
    assert before["test_delivery_code"] is None

    delivery_code = await picked_up(client, db_session, assigned)

    after = await client.get(url, headers=headers)
    assert after.status_code == 200, after.text
    assert after.json()["test_delivery_code"] == delivery_code


async def test_real_servers_never_show_the_recipients_code(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    headers: dict[str, str],
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        parcels_service,
        "get_settings",
        lambda: settings.model_copy(update={"otp_show_code": False}),
    )
    await picked_up(client, db_session, assigned)

    view = (await client.get(f"{PARCELS_URL}/{assigned.parcel_id}", headers=headers)).json()
    assert view["test_delivery_code"] is None
