"""The ``event_type`` of every ``order_events`` outbox row.

Kept apart from the modules that write them so that consumers (the WebSocket
fan-out and push notifications) can read the names without importing those
modules.
"""

from typing import Final

ORDER_CREATED: Final = "order.created"
STATUS_CHANGED: Final = "order.status_changed"
NEEDS_ATTENTION: Final = "order.needs_attention"
COURIER_OFFERED: Final = "order.courier_offered"
# An open offer was withdrawn or ran out of time; ``meta`` names the offer and courier.
OFFER_REVOKED: Final = "order.offer_revoked"
# Its meta.reason.
REVOKED_EXPIRED: Final = "expired"
REVOKED_WITHDRAWN: Final = "withdrawn"
COURIER_ASSIGNED: Final = "order.courier_assigned"
DISPATCH_RESTARTED: Final = "order.dispatch_restarted"
COURIER_ARRIVED: Final = "order.courier_arrived"
# A refund of the order's payment was requested; ``meta`` has the amount.
REFUND_REQUESTED: Final = "order.refund_requested"
