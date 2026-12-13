"""``route_order_event``: which topics each kind of event reaches (no Redis, no sockets)."""

import uuid
from typing import Any

import pytest

from app.modules.orders import event_types
from app.modules.realtime.routing import merchant_may_see, route_order_event
from app.modules.realtime.schemas import ADMIN_TOPIC, courier_topic, merchant_topic, user_topic

CUSTOMER, MERCHANT, COURIER, PREVIOUS = (uuid.uuid4() for _ in range(4))


def payload(event_type: str = event_types.STATUS_CHANGED, **fields: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "order_id": str(uuid.uuid4()),
        "short_code": "AD-1234",
        "customer_id": str(CUSTOMER),
        "merchant_id": str(MERCHANT),
        "courier_id": None,
        "dispatch_status": "none",
        "from_status": "payment_confirmed",
        "to_status": "accepted",
        "meta": {},
        "version": 3,
        "occurred_at": "2026-12-13T10:00:00+00:00",
    }
    return base | fields


def topics_by_type(routed_payload: dict[str, Any]) -> dict[str, set[str]]:
    result: dict[str, set[str]] = {}
    for routed in route_order_event(routed_payload):
        result.setdefault(routed.message.type.value, set()).update(routed.topics)
    return result


def test_status_change_reaches_customer_merchant_courier_and_admin() -> None:
    routed = topics_by_type(payload(courier_id=str(COURIER)))

    assert routed == {
        "order.updated": {
            user_topic(CUSTOMER),
            merchant_topic(MERCHANT),
            courier_topic(COURIER),
            ADMIN_TOPIC,
        }
    }


@pytest.mark.parametrize(
    ("event", "fields"),
    [
        (event_types.ORDER_CREATED, {"from_status": None, "to_status": "pending_payment"}),
        (event_types.STATUS_CHANGED, {"from_status": "pending_payment", "to_status": "cancelled"}),
        (event_types.STATUS_CHANGED, {"from_status": "pending_payment", "to_status": "failed"}),
    ],
    ids=["created", "cancelled-unpaid", "failed-unpaid"],
)
def test_unpaid_orders_never_reach_the_merchant(event: str, fields: dict[str, Any]) -> None:
    event_payload = payload(event, **fields)

    assert not merchant_may_see(event_payload)
    assert topics_by_type(event_payload) == {"order.updated": {user_topic(CUSTOMER), ADMIN_TOPIC}}


def test_paid_then_cancelled_order_reaches_the_merchant() -> None:
    assert merchant_may_see(payload(from_status="payment_confirmed", to_status="cancelled"))


def test_reassignment_also_tells_the_courier_who_lost_the_order() -> None:
    routed = topics_by_type(
        payload(
            event_types.COURIER_ASSIGNED,
            courier_id=str(COURIER),
            status="accepted",
            meta={"previous_courier_id": str(PREVIOUS)},
        )
    )

    assert courier_topic(PREVIOUS) in routed["order.updated"]
    assert courier_topic(COURIER) in routed["order.updated"]


def test_first_assignment_has_no_previous_courier() -> None:
    routed = topics_by_type(
        payload(
            event_types.COURIER_ASSIGNED,
            courier_id=str(COURIER),
            meta={"previous_courier_id": "None"},
        )
    )

    assert courier_topic("None") not in routed["order.updated"]


def test_offers_go_to_the_offered_courier_only() -> None:
    offered = payload(
        event_types.COURIER_OFFERED,
        meta={"offer_id": "o-1", "offered_courier_id": str(COURIER), "expires_at": "x"},
    )
    revoked = payload(
        event_types.OFFER_REVOKED,
        meta={"offer_id": "o-1", "offered_courier_id": str(COURIER), "reason": "withdrawn"},
    )

    assert topics_by_type(offered) == {
        "offer.new": {courier_topic(COURIER)},
        "order.updated": {ADMIN_TOPIC},
    }
    assert topics_by_type(revoked) == {
        "offer.revoked": {courier_topic(COURIER)},
        "order.updated": {ADMIN_TOPIC},
    }


def test_refund_reaches_the_customer_not_the_merchant_or_courier() -> None:
    routed = topics_by_type(
        payload(event_types.REFUND_REQUESTED, courier_id=str(COURIER), status="rejected")
    )

    assert routed == {"order.updated": {user_topic(CUSTOMER), ADMIN_TOPIC}}


def test_attention_flags_are_for_admins_only() -> None:
    routed = topics_by_type(payload(event_types.NEEDS_ATTENTION, courier_id=str(COURIER)))

    assert routed == {"order.updated": {ADMIN_TOPIC}}


def test_message_carries_the_event_id_and_time() -> None:
    event_payload = payload()

    (routed,) = route_order_event(event_payload)

    assert str(routed.message.event_id) == event_payload["event_id"]
    assert routed.message.ts.isoformat() == event_payload["occurred_at"]
