"""GET /notifications: the caller's own notifications, newest first."""

from collections.abc import Callable
from datetime import datetime

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.push import FakePushAdapter
from app.modules.notifications.service import notify_for_event
from app.modules.orders import event_types
from app.modules.orders.models import OrderStatus
from app.modules.users.models import User
from tests.modules.notifications.helpers import NOTIFICATIONS_URL, last_payload
from tests.modules.orders.helpers import Parties, advance, insert_order, insert_parties

S = OrderStatus
AuthHeaders = Callable[[User], dict[str, str]]


async def _notified_twice(
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    parties: Parties,
    now: datetime,
) -> None:
    """The customer is notified of payment, then acceptance."""
    order = await insert_order(session, parties.customer, parties.merchant)
    for status in (S.PAYMENT_CONFIRMED, S.ACCEPTED):
        await advance(session, parties, order.id, status)
        payload = await last_payload(session, order.id, event_types.STATUS_CHANGED)
        await notify_for_event(sessionmaker, FakePushAdapter(), payload, now)


async def test_lists_own_notifications_newest_first(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    parties: Parties,
    now: datetime,
    auth_headers: AuthHeaders,
) -> None:
    other = await insert_parties(db_session)
    await _notified_twice(db_session, db_sessionmaker, parties, now)
    await _notified_twice(db_session, db_sessionmaker, other, now)

    response = await client.get(NOTIFICATIONS_URL, headers=auth_headers(parties.customer))

    assert response.status_code == 200, response.text
    body = response.json()
    assert [n["kind"] for n in body["items"]] == ["order_accepted", "payment_confirmed"]
    first = body["items"][0]
    assert first["title"] == "Order accepted"
    assert first["language"] == "en"
    assert first["pushed"] is False  # no device registered
    assert first["data"]["type"] == "order_accepted"
    assert body["has_next"] is False


async def test_merchant_staff_see_their_new_order_notifications(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    parties: Parties,
    now: datetime,
    auth_headers: AuthHeaders,
) -> None:
    await _notified_twice(db_session, db_sessionmaker, parties, now)

    response = await client.get(NOTIFICATIONS_URL, headers=auth_headers(parties.owner))

    assert response.status_code == 200
    assert [n["kind"] for n in response.json()["items"]] == ["new_order"]


async def test_pages(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    parties: Parties,
    now: datetime,
    auth_headers: AuthHeaders,
) -> None:
    await _notified_twice(db_session, db_sessionmaker, parties, now)
    headers = auth_headers(parties.customer)

    first = await client.get(NOTIFICATIONS_URL, params={"page_size": 1}, headers=headers)
    second = await client.get(
        NOTIFICATIONS_URL, params={"page_size": 1, "page": 2}, headers=headers
    )

    assert first.json()["has_next"] is True
    assert [n["kind"] for n in first.json()["items"]] == ["order_accepted"]
    assert second.json()["has_next"] is False
    assert [n["kind"] for n in second.json()["items"]] == ["payment_confirmed"]


async def test_empty_list(client: AsyncClient, parties: Parties, auth_headers: AuthHeaders) -> None:
    response = await client.get(NOTIFICATIONS_URL, headers=auth_headers(parties.courier_user))

    assert response.status_code == 200
    assert response.json()["items"] == []


async def test_validation_error(
    client: AsyncClient, parties: Parties, auth_headers: AuthHeaders
) -> None:
    response = await client.get(
        NOTIFICATIONS_URL, params={"page_size": 0}, headers=auth_headers(parties.customer)
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_FAILED"


async def test_unauthorised(client: AsyncClient) -> None:
    response = await client.get(NOTIFICATIONS_URL)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


async def test_admins_have_no_notifications(
    client: AsyncClient, parties: Parties, auth_headers: AuthHeaders
) -> None:
    response = await client.get(NOTIFICATIONS_URL, headers=auth_headers(parties.admin))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"
