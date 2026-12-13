"""Who receives which WebSocket message for an ``order_events`` payload.

Every connection subscribes to topics derived on the server from its user
(``service.subscriber_for_token``), never chosen by the client:

- customer: ``user:<user id>``, their own orders;
- merchant owner / staff: ``merchant:<merchant id>`` for each merchant they
  work for;
- courier: ``courier:<courier id>``, their offers and assigned orders;
- admin: ``admin``, every order event.

``route_order_event`` addresses each event to topics:

- ``order.courier_offered``: ``offer.new`` to the offered courier;
- ``order.offer_revoked``: ``offer.revoked`` to that courier;
- ``order.needs_attention``: admins only;
- ``order.refund_requested``: the customer;
- anything else: ``order.updated`` to the customer, the merchant once the
  order was paid (merchants never see unpaid orders), the assigned courier
  and, after a reassignment, the courier who lost the order;

and every event goes to ``admin`` as ``order.updated``. The data carries ids
and the status only: clients reload the order to see the rest.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.modules.orders import event_types
from app.modules.orders.models import OrderStatus
from app.modules.realtime.schemas import (
    ADMIN_TOPIC,
    MessageType,
    ServerMessage,
    courier_topic,
    merchant_topic,
    user_topic,
)

S = OrderStatus
# Cancelled or failed straight from pending_payment: the merchant never saw it.
_UNPAID_ENDINGS = frozenset({S.CANCELLED.value, S.FAILED.value})


@dataclass(frozen=True)
class Routed:
    topics: frozenset[str]
    message: ServerMessage


def _status(payload: Mapping[str, Any]) -> str | None:
    status = payload.get("to_status") or payload.get("status")
    return str(status) if status else None


def merchant_may_see(payload: Mapping[str, Any]) -> bool:
    """False while the order has not been paid (merchants list paid orders only)."""
    if payload.get("event_type") == event_types.ORDER_CREATED:
        return False
    if _status(payload) == S.PENDING_PAYMENT.value:
        return False
    return not (
        payload.get("from_status") == S.PENDING_PAYMENT.value
        and payload.get("to_status") in _UNPAID_ENDINGS
    )


def _ts(payload: Mapping[str, Any]) -> datetime:
    try:
        return datetime.fromisoformat(str(payload["occurred_at"]))
    except (KeyError, ValueError):
        return datetime.now(UTC)


def _message(kind: MessageType, data: dict[str, Any], payload: Mapping[str, Any]) -> ServerMessage:
    return ServerMessage(type=kind, data=data, event_id=payload["event_id"], ts=_ts(payload))


def _order_updated(payload: Mapping[str, Any]) -> ServerMessage:
    return _message(
        MessageType.ORDER_UPDATED,
        {
            "order_id": payload.get("order_id"),
            "short_code": payload.get("short_code"),
            "status": _status(payload),
            "dispatch_status": payload.get("dispatch_status"),
            "version": payload.get("version"),
            "event": payload.get("event_type"),
        },
        payload,
    )


def route_order_event(payload: Mapping[str, Any]) -> list[Routed]:
    event_type = payload.get("event_type")
    meta: Mapping[str, Any] = payload.get("meta") or {}
    to_admin = Routed(frozenset({ADMIN_TOPIC}), _order_updated(payload))

    if event_type == event_types.COURIER_OFFERED:
        offer = _message(
            MessageType.OFFER_NEW,
            {
                "offer_id": meta.get("offer_id"),
                "order_id": payload.get("order_id"),
                "short_code": payload.get("short_code"),
                "expires_at": meta.get("expires_at"),
            },
            payload,
        )
        return [Routed(frozenset({courier_topic(meta.get("offered_courier_id"))}), offer), to_admin]

    if event_type == event_types.OFFER_REVOKED:
        revoked = _message(
            MessageType.OFFER_REVOKED,
            {
                "offer_id": meta.get("offer_id"),
                "order_id": payload.get("order_id"),
                "reason": meta.get("reason"),
            },
            payload,
        )
        return [
            Routed(frozenset({courier_topic(meta.get("offered_courier_id"))}), revoked),
            to_admin,
        ]

    if event_type == event_types.NEEDS_ATTENTION:
        return [to_admin]

    topics = {ADMIN_TOPIC, user_topic(payload.get("customer_id"))}
    if event_type != event_types.REFUND_REQUESTED:
        if merchant_may_see(payload):
            topics.add(merchant_topic(payload.get("merchant_id")))
        if payload.get("courier_id"):
            topics.add(courier_topic(payload["courier_id"]))
        if meta.get("previous_courier_id") not in (None, "None"):
            topics.add(courier_topic(meta["previous_courier_id"]))
    return [Routed(frozenset(topics), to_admin.message)]
