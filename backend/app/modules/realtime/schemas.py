"""WebSocket messages, close codes, Redis channels and subscription topics.

Server to client, one JSON object per text frame::

    {"type": "order.updated", "data": {...}, "event_id": "...", "ts": "..."}

``event_id`` is the ``order_events`` id (a fresh id for ``courier.location``),
so a client can drop a message it has seen; ``ts`` is when the event happened
(UTC). Messages only signal: on ``order.updated`` the client reloads the order
with ``GET /orders/{id}`` (or the merchant / courier equivalent), which is the
source of truth, and after any reconnect it reloads what it shows.

The server sends ``{"type": "ping", ...}`` every 25 s; the client answers
``{"type": "pong"}``. A client that has not answered for 60 s is closed with
4408.
"""

import uuid
from datetime import datetime
from enum import IntEnum, StrEnum
from typing import Any, Final, Literal

from pydantic import BaseModel, Field

# The outbox relay publishes order_events payloads on
# app.modules.orders.outbox.ORDER_EVENTS_CHANNEL. Messages already addressed
# to topics (courier locations) go on this one as {"topics": [...], "message": {...}}.
DIRECT_CHANNEL: Final = "realtime:direct"

ADMIN_TOPIC: Final = "admin"


def user_topic(user_id: object) -> str:
    return f"user:{user_id}"


def merchant_topic(merchant_id: object) -> str:
    return f"merchant:{merchant_id}"


def courier_topic(courier_id: object) -> str:
    return f"courier:{courier_id}"


class MessageType(StrEnum):
    ORDER_UPDATED = "order.updated"
    OFFER_NEW = "offer.new"
    OFFER_REVOKED = "offer.revoked"
    COURIER_LOCATION = "courier.location"
    PING = "ping"


class ServerMessage(BaseModel):
    type: MessageType
    data: dict[str, Any]
    # None only for ping.
    event_id: uuid.UUID | None
    ts: datetime


class ClientMessage(BaseModel):
    type: Literal["pong"]


class CloseCode(IntEnum):
    GOING_AWAY = 1001
    # Lost the Redis subscription: reconnect, then reload.
    SERVICE_RESTART = 1012
    # Fell too far behind, or the server could not subscribe: reconnect later.
    TRY_AGAIN_LATER = 1013
    UNAUTHORIZED = 4401
    # The account is suspended.
    FORBIDDEN = 4403
    PONG_TIMEOUT = 4408
    TOO_MANY_CONNECTIONS = 4429


class TicketOut(BaseModel):
    """A one-time ticket for ``/ws?ticket=...``.

    For browsers, which cannot read their access token (an httpOnly cookie).
    """

    ticket: str
    expires_in: int = Field(description="Seconds until the ticket expires; it works once.")
