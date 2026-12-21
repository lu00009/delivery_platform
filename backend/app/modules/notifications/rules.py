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

Parcel events (``parcel.*``; their ``customer_id`` is the sender):

- status -> ``picked_up``, ``delivered``, ``refused_at_pickup``,
  ``returning``, ``returned``: the sender
- ``parcel.courier_assigned``: the sender; and the courier who had it before,
  if any (``job_reassigned``); ``parcel.dispatch_restarted``: that courier
- ``parcel.refund_requested``: the sender; ``parcel.courier_offered``: the
  offered courier (``parcel_new_offer``)

The recipient's and the sender's SMS are sent by ``parcels.notify``.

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
from app.modules.parcels import event_types as parcel_event_types
from app.modules.parcels.models import ParcelStatus

K = NotificationKind
S = OrderStatus


class Audience(StrEnum):
    CUSTOMER = "customer"
    MERCHANT_STAFF = "merchant_staff"
    # The courier in meta.offered_courier_id.
    OFFERED_COURIER = "offered_courier"
    # The courier in meta.previous_courier_id, if another courier (or nobody) has the job now.
    PREVIOUS_COURIER = "previous_courier"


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


# Parcel events: ``customer_id`` in their payload is the sender.
P = ParcelStatus
_ON_PARCEL_STATUS: dict[str, list[Planned]] = {
    P.PICKED_UP: [Planned(K.PARCEL_PICKED_UP, Audience.CUSTOMER)],
    P.DELIVERED: [Planned(K.PARCEL_DELIVERED, Audience.CUSTOMER)],
    P.REFUSED_AT_PICKUP: [Planned(K.PARCEL_REFUSED, Audience.CUSTOMER)],
    P.RETURNING: [Planned(K.PARCEL_RETURNING, Audience.CUSTOMER)],
    P.RETURNED: [Planned(K.PARCEL_RETURNED, Audience.CUSTOMER)],
}

_ON_PARCEL_EVENT: dict[str, list[Planned]] = {
    parcel_event_types.COURIER_ASSIGNED: [
        Planned(K.PARCEL_COURIER_ASSIGNED, Audience.CUSTOMER),
        Planned(K.JOB_REASSIGNED, Audience.PREVIOUS_COURIER, high_priority=True),
    ],
    parcel_event_types.DISPATCH_RESTARTED: [
        Planned(K.JOB_REASSIGNED, Audience.PREVIOUS_COURIER, high_priority=True)
    ],
    parcel_event_types.REFUND_REQUESTED: [Planned(K.PARCEL_REFUND, Audience.CUSTOMER)],
    parcel_event_types.COURIER_OFFERED: [
        Planned(K.PARCEL_NEW_OFFER, Audience.OFFERED_COURIER, high_priority=True, data_only=True)
    ],
}


def plan(payload: Mapping[str, Any]) -> list[Planned]:
    """The notifications the event in ``payload`` causes; empty for most events."""
    event_type = payload.get("event_type")
    if event_type == event_types.STATUS_CHANGED:
        return list(_ON_STATUS.get(str(payload.get("to_status")), []))
    if event_type == parcel_event_types.STATUS_CHANGED:
        return list(_ON_PARCEL_STATUS.get(str(payload.get("to_status")), []))
    if str(event_type).startswith("parcel."):
        return list(_ON_PARCEL_EVENT.get(str(event_type), []))
    return list(_ON_EVENT.get(str(event_type), []))
