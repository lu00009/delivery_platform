"""Who a WebSocket connection belongs to, and courier locations for customers.

``subscriber_for_token`` checks the access token like every HTTP call does
(401 for a bad or expired token, 403 for a suspended account) and derives the
connection's topics from the user's role (see ``routing``).

``publish_courier_location`` sends the courier's position to the customer
whose order the courier is carrying (``picked_up`` or ``on_the_way``), at
most once per ``LOCATION_INTERVAL_SECONDS`` per order, through Redis so the
customer gets it whichever API instance they are connected to.
"""

import hashlib
import json
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import Unauthorized
from app.db.ids import uuid7
from app.modules.auth import service as auth_service
from app.modules.couriers import repository as couriers_repository
from app.modules.merchants import repository as merchants_repository
from app.modules.realtime import repository
from app.modules.realtime.schemas import (
    ADMIN_TOPIC,
    DIRECT_CHANNEL,
    MessageType,
    ServerMessage,
    WsTicketOut,
    courier_topic,
    merchant_topic,
    user_topic,
)
from app.modules.users import repository as users_repository
from app.modules.users.models import User, UserRole

LOCATION_INTERVAL_SECONDS: Final = 5
_LOCATION_THROTTLE_KEY = "rt:courier_location:{order_id}"

# Web apps keep the access token in an httpOnly cookie, out of reach of the
# browser's WebSocket. They fetch a ticket through their own server instead:
# random, single use, short-lived, and stored only as a hash.
TICKET_TTL_SECONDS: Final = 30
_TICKET_KEY = "rt:ticket:{digest}"


@dataclass(frozen=True)
class Subscriber:
    user_id: uuid.UUID
    role: UserRole
    topics: frozenset[str]


async def topics_for(session: AsyncSession, user: User) -> frozenset[str]:
    match user.role:
        case UserRole.CUSTOMER:
            return frozenset({user_topic(user.id)})
        case UserRole.MERCHANT_OWNER | UserRole.MERCHANT_STAFF:
            merchant_ids = await merchants_repository.merchant_ids_for_member(session, user.id)
            return frozenset(merchant_topic(m) for m in merchant_ids)
        case UserRole.COURIER:
            courier = await couriers_repository.get_by_user(session, user.id)
            return frozenset({courier_topic(courier.id)}) if courier else frozenset()
        case UserRole.ADMIN:
            return frozenset({ADMIN_TOPIC})


async def subscriber_for_token(
    session: AsyncSession, settings: Settings, token: str | None
) -> Subscriber:
    """Raises ``Unauthorized`` / ``InvalidToken`` / ``TokenExpired`` (401) or ``Forbidden``."""
    if not token:
        raise Unauthorized()
    user = await auth_service.authenticate(session, settings, token)
    return Subscriber(user_id=user.id, role=user.role, topics=await topics_for(session, user))


def _ticket_key(ticket: str) -> str:
    return _TICKET_KEY.format(digest=hashlib.sha256(ticket.encode()).hexdigest())


async def issue_ticket(redis: Redis, user: User, now: datetime) -> WsTicketOut:
    """A ticket that opens one WebSocket as ``user`` within ``TICKET_TTL_SECONDS``."""
    ticket = secrets.token_urlsafe(32)
    await redis.set(_ticket_key(ticket), str(user.id), ex=TICKET_TTL_SECONDS)
    return WsTicketOut(ticket=ticket, expires_at=now + timedelta(seconds=TICKET_TTL_SECONDS))


async def subscriber_for_ticket(session: AsyncSession, redis: Redis, ticket: str) -> Subscriber:
    """Redeems a ticket (once). Raises ``Unauthorized`` (401) or ``AccountSuspended`` (403)."""
    raw = await redis.getdel(_ticket_key(ticket))
    if raw is None:
        raise Unauthorized()
    user_id = raw.decode() if isinstance(raw, bytes) else raw
    user = await users_repository.get_by_id(session, uuid.UUID(user_id))
    if user is None:
        raise Unauthorized()
    # Suspended since the ticket was issued: refused like a token would be.
    auth_service.ensure_can_sign_in(user)
    return Subscriber(user_id=user.id, role=user.role, topics=await topics_for(session, user))


async def publish_courier_location(
    session: AsyncSession,
    redis: Redis,
    courier_id: uuid.UUID,
    *,
    lat: float,
    lng: float,
    recorded_at: datetime,
    now: datetime,
) -> bool:
    """Send the point to the customer if one is due. Returns whether it was sent."""
    delivering = await repository.order_being_delivered(session, courier_id)
    if delivering is None:
        return False
    order_id, customer_id = delivering
    due = await redis.set(
        _LOCATION_THROTTLE_KEY.format(order_id=order_id),
        "1",
        nx=True,
        ex=LOCATION_INTERVAL_SECONDS,
    )
    if not due:
        return False
    message = ServerMessage(
        type=MessageType.COURIER_LOCATION,
        data={
            "order_id": str(order_id),
            "lat": lat,
            "lng": lng,
            "recorded_at": recorded_at.isoformat(),
        },
        event_id=uuid7(),
        ts=now,
    )
    await redis.publish(
        DIRECT_CHANNEL,
        json.dumps(
            {"topics": [user_topic(customer_id)], "message": message.model_dump(mode="json")}
        ),
    )
    return True
