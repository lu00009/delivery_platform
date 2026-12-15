"""``notify_for_event``: who is pushed what, in which language, once per event."""

from datetime import datetime, timedelta

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.push import FakePushAdapter
from app.modules.devices.models import DeviceApp
from app.modules.dispatch.geo import CourierGeo
from app.modules.notifications.service import NotifyResult, notify_for_event
from app.modules.orders import event_types
from app.modules.orders.models import OrderStatus
from app.modules.platform_settings.models import DEFAULT_VALUES
from app.modules.users.models import Language
from tests.modules.dispatch.helpers import accepted_order, put_on_shift, run
from tests.modules.notifications.helpers import (
    add_device,
    last_payload,
    notifications_of,
    tokens_of,
)
from tests.modules.orders.helpers import Parties, advance, confirm_paid, insert_order

S = OrderStatus


async def _paid_payload(session: AsyncSession, parties: Parties) -> dict[str, object]:
    order = await insert_order(session, parties.customer, parties.merchant)
    await confirm_paid(session, [order.id])
    return await last_payload(session, order.id, event_types.STATUS_CHANGED)


async def test_payment_confirmed_tells_the_customer_in_their_language_and_the_merchant(
    db_session: AsyncSession,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    push: FakePushAdapter,
    now: datetime,
    parties: Parties,
) -> None:
    parties.customer.preferred_language = Language.AM
    await add_device(db_session, parties.customer, "customer-phone", DeviceApp.CUSTOMER)
    await add_device(db_session, parties.owner, "merchant-tablet", DeviceApp.MERCHANT)
    payload = await _paid_payload(db_session, parties)

    result = await notify_for_event(db_sessionmaker, push, payload, now)

    assert result == NotifyResult(notified=2, pushes_sent=2, tokens_removed=0)
    to_customer, to_merchant = sorted(push.sent, key=lambda m: m.token)
    assert to_customer.token == "customer-phone"
    assert to_customer.title == "ክፍያ ተረጋግጧል"
    assert str(payload["short_code"]) in to_customer.body
    assert not to_customer.high_priority and not to_customer.data_only
    assert not to_customer.android_alarm
    assert to_customer.data == {
        "type": "payment_confirmed",
        "event_id": payload["event_id"],
        "order_id": payload["order_id"],
        "short_code": payload["short_code"],
    }
    assert to_merchant.token == "merchant-tablet"
    assert to_merchant.title == "New order"
    assert to_merchant.high_priority and not to_merchant.data_only
    # The merchant app rings until acknowledged (Android); iOS gets an alert.
    assert to_merchant.android_alarm
    assert to_merchant.data["type"] == "new_order"
    # So the app stops ringing at the auto-reject time even if never opened.
    timeout = timedelta(seconds=int(str(DEFAULT_VALUES["merchant_accept_timeout_sec"])))
    assert datetime.fromisoformat(to_merchant.data["accept_deadline_at"]) == (
        datetime.fromisoformat(str(payload["occurred_at"])) + timeout
    )

    (stored,) = await notifications_of(db_session, parties.customer)
    assert stored.kind == "payment_confirmed"
    assert stored.language == Language.AM
    assert (stored.title, stored.body) == (to_customer.title, to_customer.body)
    assert str(stored.event_id) == payload["event_id"]
    assert stored.pushed_at == now
    assert [n.kind for n in await notifications_of(db_session, parties.owner)] == ["new_order"]


async def test_the_same_event_twice_pushes_once(
    db_session: AsyncSession,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    push: FakePushAdapter,
    now: datetime,
    parties: Parties,
) -> None:
    await add_device(db_session, parties.customer, "customer-phone", DeviceApp.CUSTOMER)
    payload = await _paid_payload(db_session, parties)

    await notify_for_event(db_sessionmaker, push, payload, now)
    again = await notify_for_event(db_sessionmaker, push, payload, now)

    assert again == NotifyResult()
    assert [m.token for m in push.sent] == ["customer-phone"]
    assert len(await notifications_of(db_session, parties.customer)) == 1


async def test_unregistered_tokens_are_deleted_and_the_rest_still_pushed(
    db_session: AsyncSession,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    push: FakePushAdapter,
    now: datetime,
    parties: Parties,
) -> None:
    await add_device(db_session, parties.customer, "old-phone", DeviceApp.CUSTOMER)
    await add_device(db_session, parties.customer, "new-phone", DeviceApp.CUSTOMER)
    push.unregistered.add("old-phone")
    payload = await _paid_payload(db_session, parties)

    result = await notify_for_event(db_sessionmaker, push, payload, now)

    assert result.tokens_removed == 1
    assert await tokens_of(db_session, parties.customer) == {"new-phone"}
    assert [m.token for m in push.sent if m.data["type"] == "payment_confirmed"] == ["new-phone"]


async def test_user_without_devices_still_gets_the_in_app_notification(
    db_session: AsyncSession,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    push: FakePushAdapter,
    now: datetime,
    parties: Parties,
) -> None:
    await add_device(db_session, parties.customer, "only-dead", DeviceApp.CUSTOMER)
    push.unregistered.add("only-dead")
    payload = await _paid_payload(db_session, parties)

    await notify_for_event(db_sessionmaker, push, payload, now)

    (stored,) = await notifications_of(db_session, parties.customer)
    assert stored.pushed_at is None
    assert await tokens_of(db_session, parties.customer) == set()


async def test_new_offer_is_a_high_priority_data_message_for_the_offered_courier(
    db_session: AsyncSession,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    push: FakePushAdapter,
    now: datetime,
    parties: Parties,
) -> None:
    geo = CourierGeo(redis)
    await add_device(db_session, parties.courier_user, "courier-phone", DeviceApp.COURIER)
    order = await accepted_order(db_session, parties)
    await put_on_shift(db_session, geo, parties.courier, km=1, seen_at=now)
    offer = (await run(db_session, geo, order.id, now)).offer
    assert offer is not None
    payload = await last_payload(db_session, order.id, event_types.COURIER_OFFERED)

    await notify_for_event(db_sessionmaker, push, payload, now)

    (message,) = push.sent
    assert message.token == "courier-phone"
    assert message.high_priority and message.data_only
    assert message.data["type"] == "new_offer"
    assert message.data["offer_id"] == str(offer.id)
    assert message.data["expires_at"] == offer.expires_at.isoformat()


async def test_refund_names_the_amount(
    db_session: AsyncSession,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    push: FakePushAdapter,
    now: datetime,
    parties: Parties,
) -> None:
    parties.customer.preferred_language = Language.OM
    await add_device(db_session, parties.customer, "customer-phone", DeviceApp.CUSTOMER)
    payload = await _paid_payload(db_session, parties)
    refund = payload | {
        "event_id": "01a27114-2cf1-7306-b2b5-ce19d97163bb",
        "event_type": event_types.REFUND_REQUESTED,
        "meta": {"amount_santim": 30_500},
    }

    await notify_for_event(db_sessionmaker, push, refund, now)

    (message,) = push.sent
    assert message.data["type"] == "refund"
    assert "305.00" in message.body
    assert message.title == "Maallaqni keessan deebi'aa jira"


async def test_events_without_a_notification_change_nothing(
    db_session: AsyncSession,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    push: FakePushAdapter,
    now: datetime,
    parties: Parties,
) -> None:
    await add_device(db_session, parties.customer, "customer-phone", DeviceApp.CUSTOMER)
    order = await insert_order(db_session, parties.customer, parties.merchant)
    await advance(db_session, parties, order.id, S.PREPARING)
    payload = await last_payload(db_session, order.id, event_types.STATUS_CHANGED)
    assert payload["to_status"] == "preparing"

    assert await notify_for_event(db_sessionmaker, push, payload, now) == NotifyResult()
    assert push.sent == []
