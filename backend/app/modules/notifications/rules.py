"""Which order events become push notifications, and for whom.

``plan`` reads an ``order_events`` payload (see ``state_machine``) and needs
no database, so the outbox relay can call it to skip events that notify no
one. Recipients are named by audience; ``service`` turns them into users.

- status -> ``payment_confirmed``: customer ``payment_confirmed``; merchant
  staff ``new_order`` (high priority, an Android alarm: the merchant app
  rings until someone acknowledges it)
- status -> ``accepted``: customer ``order_accepted``
- status -> ``rejected``: customer ``order_rejected``
- ``order.courier_assigned``: customer ``courier_assigned``
- status -> ``picked_up``: customer ``order_picked_up``
- status -> ``delivered``: customer ``order_delivered``
- ``order.refund_requested``: customer ``refund``
- ``order.courier_offered``: the offered courier ``new_offer`` (high
  priority, data only: the courier app shows its own offer screen)

``courier_assigned`` comes from the dispatch event, not the status: an order
assigned during preparation never enters the ``courier_assigned`` status,
and one assigned later would otherwise notify twice.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from app.modules.notifications.models import NotificationKind
from app.modules.orders import event_types
from app.modules.orders.models import OrderStatus

K = NotificationKind
S = OrderStatus


class Audience(StrEnum):
    CUSTOMER = "customer"
    MERCHANT_STAFF = "merchant_staff"
    # The courier in meta.offered_courier_id.
    OFFERED_COURIER = "offered_courier"


@dataclass(frozen=True)
class Planned:
    kind: NotificationKind
    audience: Audience
    high_priority: bool = False
    data_only: bool = False
    android_alarm: bool = False


_ON_STATUS: dict[str, list[Planned]] = {
    S.PAYMENT_CONFIRMED: [
        Planned(K.PAYMENT_CONFIRMED, Audience.CUSTOMER),
        Planned(K.NEW_ORDER, Audience.MERCHANT_STAFF, high_priority=True, android_alarm=True),
    ],
    S.ACCEPTED: [Planned(K.ORDER_ACCEPTED, Audience.CUSTOMER)],
    S.REJECTED: [Planned(K.ORDER_REJECTED, Audience.CUSTOMER)],
    S.PICKED_UP: [Planned(K.ORDER_PICKED_UP, Audience.CUSTOMER)],
    S.DELIVERED: [Planned(K.ORDER_DELIVERED, Audience.CUSTOMER)],
}

_ON_EVENT: dict[str, list[Planned]] = {
    event_types.COURIER_ASSIGNED: [Planned(K.COURIER_ASSIGNED, Audience.CUSTOMER)],
    event_types.REFUND_REQUESTED: [Planned(K.REFUND, Audience.CUSTOMER)],
    event_types.COURIER_OFFERED: [
        Planned(K.NEW_OFFER, Audience.OFFERED_COURIER, high_priority=True, data_only=True)
    ],
}


def plan(payload: Mapping[str, Any]) -> list[Planned]:
    """The notifications the event in ``payload`` causes; empty for most events."""
    event_type = payload.get("event_type")
    if event_type == event_types.STATUS_CHANGED:
        return list(_ON_STATUS.get(str(payload.get("to_status")), []))
    return list(_ON_EVENT.get(str(event_type), []))
