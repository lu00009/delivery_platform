"""``parcel_events.event_type`` values (and the payload's ``event_type``)."""

from typing import Final

STATUS_CHANGED: Final = "parcel.status_changed"
NEEDS_ATTENTION: Final = "parcel.needs_attention"
COURIER_OFFERED: Final = "parcel.courier_offered"
OFFER_REVOKED: Final = "parcel.offer_revoked"
COURIER_ASSIGNED: Final = "parcel.courier_assigned"
DISPATCH_RESTARTED: Final = "parcel.dispatch_restarted"
COURIER_ARRIVED: Final = "parcel.courier_arrived"
REFUND_REQUESTED: Final = "parcel.refund_requested"
