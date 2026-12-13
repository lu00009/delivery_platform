"""Concurrent ``POST /checkout/place`` calls, on real connections.

The usual fixtures run every session of a test on one connection (with
savepoints), where row locks and unique-index waits cannot happen and two
requests cannot even run at once. These tests use the app's real engine
instead: each request gets its own pooled connection and transaction, the
rows they need are committed, and the ``live`` fixture deletes them after.
"""

import asyncio
import contextlib
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from redis.asyncio import Redis
from sqlalchemy import Row, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.storage import InMemoryStorage, get_storage
from app.db.session import get_sessionmaker
from app.main import create_app
from app.modules.addresses.models import Address
from app.modules.browse.router import utc_now
from app.modules.cart.models import CartItem
from app.modules.catalog.models import MenuSection, Product
from app.modules.checkout import repository as checkout_repository
from app.modules.merchants.models import Merchant
from app.modules.orders.models import (
    CheckoutGroup,
    Order,
    OrderEvent,
    OrderItem,
    OrderStatusHistory,
)
from app.modules.promos.models import PromoCode
from app.modules.users.models import User, UserRole
from app.modules.zones.models import DeliveryZone
from tests.factories import make_user_factory
from tests.modules.checkout.helpers import (
    WEDNESDAY_10_00,
    add_to_cart,
    error_code,
    insert_address,
    insert_promo,
    insert_shop,
    insert_zone,
    place,
    quote_id,
)

Headers = Callable[[User], dict[str, str]]
MEET_TIMEOUT_SECONDS = 0.5


@dataclass
class Live:
    app: FastAPI
    client: AsyncClient
    sessionmaker: async_sessionmaker[AsyncSession]
    user_ids: list[uuid.UUID] = field(default_factory=list)
    merchant_ids: list[uuid.UUID] = field(default_factory=list)
    zone_ids: list[uuid.UUID] = field(default_factory=list)
    promo_ids: list[uuid.UUID] = field(default_factory=list)


@dataclass
class Shopper:
    user: User
    headers: dict[str, str]
    address: Address


async def _delete_committed(live: Live) -> None:
    async with live.sessionmaker() as session:
        users, merchants = live.user_ids, live.merchant_ids
        orders = select(Order.id).where(Order.customer_id.in_(users))
        await session.execute(delete(OrderEvent).where(OrderEvent.order_id.in_(orders)))
        await session.execute(
            delete(OrderStatusHistory).where(OrderStatusHistory.order_id.in_(orders))
        )
        await session.execute(delete(OrderItem).where(OrderItem.order_id.in_(orders)))
        await session.execute(delete(Order).where(Order.customer_id.in_(users)))
        await session.execute(delete(CheckoutGroup).where(CheckoutGroup.customer_id.in_(users)))
        await session.execute(delete(PromoCode).where(PromoCode.id.in_(live.promo_ids)))
        # Products before sections (RESTRICT); a merchant takes its hours and staff along.
        await session.execute(delete(Product).where(Product.merchant_id.in_(merchants)))
        await session.execute(delete(MenuSection).where(MenuSection.merchant_id.in_(merchants)))
        await session.execute(delete(Merchant).where(Merchant.id.in_(merchants)))
        await session.execute(delete(DeliveryZone).where(DeliveryZone.id.in_(live.zone_ids)))
        # Users take their carts, addresses and idempotency keys along.
        await session.execute(delete(User).where(User.id.in_(users)))
        await session.commit()


@pytest.fixture
async def live(
    test_database: None, redis: Redis, settings: Settings, storage: InMemoryStorage
) -> AsyncIterator[Live]:
    """An app on the real engine (no shared test connection) and cleanup of what tests commit."""
    app = create_app(settings)
    app.dependency_overrides[get_storage] = lambda: storage
    app.dependency_overrides[utc_now] = lambda: WEDNESDAY_10_00
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        state = Live(app=app, client=client, sessionmaker=get_sessionmaker())
        try:
            yield state
        finally:
            await _delete_committed(state)


async def _shop(live: Live, *, stock_qty: int | None) -> Product:
    """Commit an active zone and an open merchant with one product (250 ETB)."""
    async with live.sessionmaker() as session:
        owner = await make_user_factory(session)(role=UserRole.MERCHANT_OWNER)
        live.user_ids.append(owner.id)
        zone = await insert_zone(session)
        live.zone_ids.append(zone.id)
        merchant, product = await insert_shop(session, owner, stock_qty=stock_qty)
        live.merchant_ids.append(merchant.id)
        await session.commit()
    return product


async def _shopper(live: Live, auth_headers: Headers) -> Shopper:
    async with live.sessionmaker() as session:
        user = await make_user_factory(session)(role=UserRole.CUSTOMER)
        live.user_ids.append(user.id)
        address = await insert_address(session, user)
        await session.commit()
    return Shopper(user=user, headers=auth_headers(user), address=address)


async def _all_at_once(
    live: Live, monkeypatch: pytest.MonkeyPatch, *calls: Awaitable[Response]
) -> list[Response]:
    """Run the requests so that, without locks, they would surely interleave.

    They start together: none gets past dependency resolution until all have
    got there. Then each waits, after reading the cart and its products, for
    the others to have read theirs too, for at most ``MEET_TIMEOUT_SECONDS``.
    With the locks, a second request is blocked before that read until the
    first commits, so the first waits out the timeout alone; without them,
    every request would read the same stock and counts and all would succeed.
    """
    start = asyncio.Barrier(len(calls))
    after_read = asyncio.Barrier(len(calls))
    read_cart = checkout_repository.cart_lines

    async def synchronised_now() -> datetime:
        await start.wait()
        return WEDNESDAY_10_00

    async def cart_lines_then_meet(
        session: AsyncSession, cart_id: uuid.UUID
    ) -> list[Row[CartItem, Product, Merchant]]:
        rows = await read_cart(session, cart_id)
        with contextlib.suppress(TimeoutError, asyncio.BrokenBarrierError):
            await asyncio.wait_for(after_read.wait(), MEET_TIMEOUT_SECONDS)
        return rows

    live.app.dependency_overrides[utc_now] = synchronised_now
    monkeypatch.setattr(checkout_repository, "cart_lines", cart_lines_then_meet)
    try:
        return list(await asyncio.gather(*calls))
    finally:
        live.app.dependency_overrides[utc_now] = lambda: WEDNESDAY_10_00
        monkeypatch.undo()


async def _count_groups(live: Live) -> int:
    async with live.sessionmaker() as session:
        count = await session.scalar(
            select(func.count())
            .select_from(CheckoutGroup)
            .where(CheckoutGroup.customer_id.in_(live.user_ids))
        )
    return count or 0


async def test_same_key_twice_at_once_creates_one_checkout(
    live: Live, auth_headers: Headers, monkeypatch: pytest.MonkeyPatch
) -> None:
    product = await _shop(live, stock_qty=10)
    shopper = await _shopper(live, auth_headers)
    await add_to_cart(live.client, shopper.headers, product)
    quote = await quote_id(live.client, shopper.headers, shopper.address)

    first, second = await _all_at_once(
        live,
        monkeypatch,
        place(live.client, shopper.headers, quote, key="double-tap"),
        place(live.client, shopper.headers, quote, key="double-tap"),
    )

    assert first.status_code == second.status_code == 201, (first.text, second.text)
    assert first.json() == second.json()
    assert await _count_groups(live) == 1
    async with live.sessionmaker() as session:
        stock = await session.scalar(select(Product.stock_qty).where(Product.id == product.id))
    assert stock == 9


async def test_two_customers_racing_for_the_last_item(
    live: Live, auth_headers: Headers, monkeypatch: pytest.MonkeyPatch
) -> None:
    product = await _shop(live, stock_qty=1)
    alice = await _shopper(live, auth_headers)
    bob = await _shopper(live, auth_headers)
    for shopper in (alice, bob):
        await add_to_cart(live.client, shopper.headers, product)
    quotes = [await quote_id(live.client, s.headers, s.address) for s in (alice, bob)]

    responses = await _all_at_once(
        live,
        monkeypatch,
        place(live.client, alice.headers, quotes[0]),
        place(live.client, bob.headers, quotes[1]),
    )

    assert sorted(r.status_code for r in responses) == [201, 409]
    (lost,) = [r for r in responses if r.status_code == 409]
    assert error_code(lost) == "CART_HAS_PROBLEMS"
    (item,) = lost.json()["error"]["details"]["items"]
    assert item["problems"] == ["OUT_OF_STOCK"]
    assert item["available_qty"] == 0
    assert await _count_groups(live) == 1
    async with live.sessionmaker() as session:
        stock = await session.scalar(select(Product.stock_qty).where(Product.id == product.id))
    assert stock == 0


async def test_two_customers_racing_for_the_last_promo_use(
    live: Live, auth_headers: Headers, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Different products, so only the promo code's lock can keep them apart.
    products = [await _shop(live, stock_qty=None) for _ in range(2)]
    async with live.sessionmaker() as session:
        promo = await insert_promo(
            session, code=f"ONCE{uuid.uuid4().hex[:6].upper()}", usage_limit=1
        )
        live.promo_ids.append(promo.id)
        await session.commit()
    alice = await _shopper(live, auth_headers)
    bob = await _shopper(live, auth_headers)
    for shopper, product in zip((alice, bob), products, strict=True):
        await add_to_cart(live.client, shopper.headers, product)
    quotes = [await quote_id(live.client, s.headers, s.address, promo.code) for s in (alice, bob)]

    responses = await _all_at_once(
        live,
        monkeypatch,
        place(live.client, alice.headers, quotes[0]),
        place(live.client, bob.headers, quotes[1]),
    )

    assert sorted(r.status_code for r in responses) == [201, 409]
    (lost,) = [r for r in responses if r.status_code == 409]
    assert error_code(lost) == "PROMO_USAGE_LIMIT_REACHED"
    assert await _count_groups(live) == 1
