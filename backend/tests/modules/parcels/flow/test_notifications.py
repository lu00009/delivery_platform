"""What parcel events send: pushes (``notifications``), SMS (``parcels.notify``) and tracking."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
import structlog
from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.push import FakePushAdapter
from app.core.sms import InMemorySmsAdapter
from app.modules.devices.models import DeviceApp
from app.modules.dispatch.geo import CourierGeo
from app.modules.notifications.service import notify_for_event
from app.modules.parcels import event_types as parcel_events
from app.modules.parcels import notify, outbox
from app.modules.parcels.codes import CodeKind
from app.modules.parcels.models import ParcelEvent
from app.modules.payments.providers import FakeProvider
from app.modules.users.models import Language, User, UserRole
from tests.factories import UserFactory
from tests.modules.notifications.helpers import add_device
from tests.modules.parcels.flow.helpers import (
    NOW,
    TRACK_URL,
    Assigned,
    accept_through_api,
    add_courier,
    admin_url,
    code_of,
    courier_url,
    fresh_parcel,
    new_parcel,
    paid_parcel,
    picked_up,
    run_engine,
)

RECIPIENT_PHONE = "+251911000002"  # create_body's recipient, normalised


async def payload_of(
    session: AsyncSession, parcel_id: uuid.UUID, event_type: str, to_status: str | None = None
) -> dict[str, Any]:
    rows = await session.scalars(
        select(ParcelEvent)
        .where(ParcelEvent.parcel_id == parcel_id, ParcelEvent.event_type == event_type)
        .order_by(ParcelEvent.created_at.desc(), ParcelEvent.id.desc())
    )
    for row in rows:
        if to_status is None or row.payload.get("to_status") == to_status:
            return dict(row.payload)
    raise AssertionError(f"no {event_type} {to_status or ''}")


@pytest.fixture
def sms() -> InMemorySmsAdapter:
    return InMemorySmsAdapter()


# ---------------------------------------------------------------------------
# Pushes


async def test_the_sender_is_pushed_when_a_courier_is_assigned_and_picks_up(
    db_session: AsyncSession,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    client: AsyncClient,
    assigned: Assigned,
    sender: User,
) -> None:
    sender.preferred_language = Language.EN
    await add_device(db_session, sender, "sender-phone", DeviceApp.CUSTOMER)
    await picked_up(client, db_session, assigned)
    push = FakePushAdapter()

    for event_type, to_status in [
        (parcel_events.COURIER_ASSIGNED, None),
        (parcel_events.STATUS_CHANGED, "picked_up"),
    ]:
        payload = await payload_of(db_session, assigned.parcel_id, event_type, to_status)
        await notify_for_event(db_sessionmaker, push, payload, NOW)

    assert [m.data["type"] for m in push.sent] == ["parcel_courier_assigned", "parcel_picked_up"]
    assert all(m.token == "sender-phone" for m in push.sent)
    assert all(m.data["parcel_id"] == str(assigned.parcel_id) for m in push.sent)
    parcel = await fresh_parcel(db_session, assigned.parcel_id)
    assert parcel.short_code in push.sent[1].body
    # The recipient's code is never in the sender's push.
    code = await code_of(db_session, assigned.parcel_id, CodeKind.DELIVERY)
    assert all(code not in m.body for m in push.sent)


async def test_the_offered_courier_gets_a_ringing_data_push(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    headers: dict[str, str],
    fake: FakeProvider,
    geo: CourierGeo,
) -> None:
    parcel_id = await paid_parcel(client, db_session, headers, fake)
    rider = await add_courier(db_session, geo)
    await add_device(db_session, rider.user, "rider-phone", DeviceApp.COURIER)
    result = await run_engine(db_session, geo, parcel_id)
    assert result.offer is not None
    payload = await payload_of(db_session, parcel_id, parcel_events.COURIER_OFFERED)
    push = FakePushAdapter()

    await notify_for_event(db_sessionmaker, push, payload, NOW)

    (message,) = push.sent
    assert message.token == "rider-phone"
    assert message.high_priority and message.data_only
    assert message.data["type"] == "parcel_new_offer"
    assert message.data["offer_id"] == str(result.offer.id)


async def test_the_previous_courier_hears_of_a_reassignment(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    assigned: Assigned,
    geo: CourierGeo,
    admin_headers: dict[str, str],
) -> None:
    await add_device(db_session, assigned.rider.user, "first-phone", DeviceApp.COURIER)
    second = await add_courier(db_session, geo, km=1)
    response = await client.post(
        admin_url(assigned.parcel_id, "reassign"),
        json={"courier_id": str(second.courier.id), "reason": "Closer"},
        headers=admin_headers,
    )
    assert response.status_code == 200, response.text
    payload = await payload_of(db_session, assigned.parcel_id, parcel_events.COURIER_ASSIGNED)
    push = FakePushAdapter()

    await notify_for_event(db_sessionmaker, push, payload, NOW)

    to_first = [m for m in push.sent if m.token == "first-phone"]
    assert [m.data["type"] for m in to_first] == ["job_reassigned"]


# ---------------------------------------------------------------------------
# SMS


async def test_the_recipient_gets_the_code_and_link_once_in_amharic_and_english(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    redis: Redis,
    sms: InMemorySmsAdapter,
    settings: Settings,
) -> None:
    code = await picked_up(client, db_session, assigned)
    parcel = await fresh_parcel(db_session, assigned.parcel_id)
    payload = await payload_of(
        db_session, assigned.parcel_id, parcel_events.STATUS_CHANGED, "picked_up"
    )
    assert notify.sms_plan(payload) == notify.SmsKind.RECIPIENT_PICKED_UP

    with structlog.testing.capture_logs() as logs:
        sent = await notify.send_sms_for_event(db_session, redis, sms, settings, payload)
    again = await notify.send_sms_for_event(db_session, redis, sms, settings, payload)

    assert (sent, again) == (True, False)
    (message,) = sms.outbox
    assert message.phone == RECIPIENT_PHONE
    assert code in message.text
    assert f"/{parcel.tracking_token}" in message.text
    assert "ኮድ" in message.text and "Track:" in message.text  # Amharic, then English
    # Never the code or the full phone in the logs.
    text = repr(logs)
    assert code not in text and RECIPIENT_PHONE not in text


async def test_a_recipient_who_is_a_user_gets_their_language(
    client: AsyncClient,
    db_session: AsyncSession,
    headers: dict[str, str],
    fake: FakeProvider,
    geo: CourierGeo,
    user_factory: UserFactory,
    auth_headers: Callable[[User], dict[str, str]],
    redis: Redis,
    sms: InMemorySmsAdapter,
    settings: Settings,
) -> None:
    recipient = await user_factory(
        role=UserRole.CUSTOMER, phone=RECIPIENT_PHONE, preferred_language=Language.OM
    )
    parcel_id = await paid_parcel(client, db_session, headers, fake)
    assert (await fresh_parcel(db_session, parcel_id)).recipient_user_id == recipient.id
    rider = await add_courier(db_session, geo)
    rider_headers = auth_headers(rider.user)
    await accept_through_api(client, db_session, geo, parcel_id, rider, rider_headers)
    await picked_up(client, db_session, Assigned(parcel_id, rider, rider_headers))
    payload = await payload_of(db_session, parcel_id, parcel_events.STATUS_CHANGED, "picked_up")

    await notify.send_sms_for_event(db_session, redis, sms, settings, payload)

    (message,) = sms.outbox
    assert message.text.startswith("Koodii ")
    assert "Track:" not in message.text


async def test_the_recipient_hears_the_courier_is_arriving(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    redis: Redis,
    sms: InMemorySmsAdapter,
    settings: Settings,
) -> None:
    code = await picked_up(client, db_session, assigned)
    await client.post(
        courier_url(assigned.parcel_id, "arrived-at-dropoff"), headers=assigned.headers
    )
    payload = await payload_of(
        db_session, assigned.parcel_id, parcel_events.STATUS_CHANGED, "at_dropoff"
    )

    await notify.send_sms_for_event(db_session, redis, sms, settings, payload)

    (message,) = sms.outbox
    assert message.phone == RECIPIENT_PHONE
    assert code not in message.text


async def test_the_sender_gets_the_return_code_by_sms(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    sender: User,
    admin_headers: dict[str, str],
    redis: Redis,
    sms: InMemorySmsAdapter,
    settings: Settings,
) -> None:
    sender.preferred_language = Language.EN
    await picked_up(client, db_session, assigned)
    response = await client.post(
        admin_url(assigned.parcel_id, "return"), json={"reason": "Refused"}, headers=admin_headers
    )
    assert response.status_code == 200, response.text
    payload = await payload_of(
        db_session, assigned.parcel_id, parcel_events.STATUS_CHANGED, "returning"
    )

    await notify.send_sms_for_event(db_session, redis, sms, settings, payload)

    (message,) = sms.outbox
    assert message.phone == sender.phone
    assert await code_of(db_session, assigned.parcel_id, CodeKind.DELIVERY) in message.text
    assert "coming back" in message.text


async def test_events_without_an_sms_send_nothing(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    redis: Redis,
    sms: InMemorySmsAdapter,
    settings: Settings,
) -> None:
    payload = await payload_of(db_session, assigned.parcel_id, parcel_events.COURIER_ASSIGNED)

    assert notify.sms_plan(payload) is None
    assert await notify.send_sms_for_event(db_session, redis, sms, settings, payload) is False
    assert sms.outbox == []


async def test_the_relay_queues_pushes_and_sms_for_each_event_once(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
    push_tasks: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sms_tasks: list[dict[str, Any]] = []
    monkeypatch.setattr(notify, "_send_task", sms_tasks.append)
    await picked_up(client, db_session, assigned)

    handled, more = await outbox.relay_batch(db_session, notify.enqueue_for_event)
    second, _ = await outbox.relay_batch(db_session, notify.enqueue_for_event)

    assert handled > 0 and not more and second == 0
    assert [p["to_status"] for p in sms_tasks] == ["picked_up"]
    pushed = {p.get("to_status") or p["event_type"] for p in push_tasks}
    assert {"picked_up", parcel_events.COURIER_ASSIGNED} <= pushed


# ---------------------------------------------------------------------------
# Tracking


async def test_the_tracking_link_shows_the_status_only(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Assigned,
) -> None:
    parcel = await fresh_parcel(db_session, assigned.parcel_id)

    response = await client.get(f"{TRACK_URL}/{parcel.tracking_token}")
    unknown = await client.get(f"{TRACK_URL}/not-a-real-token")

    assert response.status_code == 200, response.text
    assert set(response.json()) == {"short_code", "status", "size", "updated_at"}
    assert response.json()["status"] == "courier_assigned"
    assert unknown.status_code == 404


async def test_an_unpaid_parcel_has_no_tracking_link(
    client: AsyncClient, db_session: AsyncSession, headers: dict[str, str]
) -> None:
    parcel_id = await new_parcel(client, headers)

    assert (await fresh_parcel(db_session, parcel_id)).tracking_token is None
