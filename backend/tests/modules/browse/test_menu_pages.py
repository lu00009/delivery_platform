"""FX11: the paginated public menu and the merchant slug backfill."""

import importlib.util
import time as clock
from datetime import UTC, datetime, time
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import insert, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.ids import uuid7
from app.modules.browse.router import utc_now
from app.modules.catalog.models import MenuSection, Product
from app.modules.merchants.models import Merchant
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.catalog.helpers import API, error_code, insert_merchant, insert_section

MERCHANTS_URL = f"{API}/merchants"
WEDNESDAY_10_00 = datetime(2026, 12, 9, 7, 0, tzinfo=UTC)
ALL_DAY: dict[int, tuple[time, time] | None] = dict.fromkeys(range(7), (time(0, 0), time(23, 59)))
MIGRATION = (
    Path(__file__).parents[3]
    / "alembic/versions/20261214_1400_d4e6f8a0b2c3_menu_pagination_and_slug_backfill.py"
)


@pytest.fixture(autouse=True)
def pinned_clock(app: FastAPI) -> None:
    app.dependency_overrides[utc_now] = lambda: WEDNESDAY_10_00


@pytest.fixture
async def owner(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.MERCHANT_OWNER)


async def bulk_products(
    session: AsyncSession, section: MenuSection, count: int, prefix: str, **fields: Any
) -> None:
    """``count`` products named ``<prefix> 0001`` ...; a few share a sort_order and name."""
    await session.execute(
        insert(Product),
        [
            {
                "id": uuid7(),
                "merchant_id": section.merchant_id,
                "section_id": section.id,
                "name": f"{prefix} {i // 2:04d}",  # pairs share a name: the id breaks the tie
                "price_santim": 1000 + i,
                "sort_order": i // 100,
                **fields,
            }
            for i in range(count)
        ],
    )


@pytest.fixture
async def menu(db_session: AsyncSession, owner: User) -> tuple[Merchant, MenuSection, MenuSection]:
    merchant = await insert_merchant(db_session, owner, slug="big-menu", hours=ALL_DAY)
    first = await insert_section(db_session, merchant, "Burgers", sort_order=0)
    second = await insert_section(db_session, merchant, "Drinks", sort_order=1)
    hidden = await insert_section(db_session, merchant, "Hidden", sort_order=2)
    await bulk_products(db_session, first, 25, "Burger")
    await bulk_products(db_session, second, 45, "Drink")
    await bulk_products(db_session, hidden, 3, "Gone", is_available=False)
    return merchant, first, second


async def all_pages(
    client: AsyncClient, url: str, params: dict[str, Any]
) -> list[list[dict[str, Any]]]:
    pages: list[list[dict[str, Any]]] = []
    cursor: str | None = None
    while True:
        query = {**params, **({"cursor": cursor} if cursor else {})}
        response = await client.get(url, params=query)
        assert response.status_code == 200, response.text
        pages.append(response.json()["items"])
        cursor = response.json()["next_cursor"]
        if cursor is None:
            return pages


async def test_detail_has_counts_and_the_first_sections_first_page(
    client: AsyncClient, menu: tuple[Merchant, MenuSection, MenuSection]
) -> None:
    response = await client.get(f"{MERCHANTS_URL}/big-menu")

    assert response.status_code == 200, response.text
    first, second = response.json()["sections"]
    assert (first["name"], first["product_count"], len(first["products"])) == ("Burgers", 25, 20)
    assert first["next_cursor"] is not None
    assert (second["name"], second["product_count"], second["products"]) == ("Drinks", 45, [])
    assert second["next_cursor"] is None


async def test_section_pages_follow_the_cursor_in_a_stable_order(
    client: AsyncClient,
    db_session: AsyncSession,
    menu: tuple[Merchant, MenuSection, MenuSection],
) -> None:
    merchant, first, second = menu
    url = f"{MERCHANTS_URL}/{merchant.id}/products"

    pages = await all_pages(client, url, {"section_id": str(second.id), "limit": 20})

    assert [len(p) for p in pages] == [20, 20, 5]
    items = [item for page in pages for item in page]
    assert len({i["id"] for i in items}) == 45
    assert all(i["section_id"] == str(second.id) for i in items)
    keys = [(i["name"], i["id"]) for i in items]
    assert keys == sorted(keys)  # one sort_order here: name, then id
    # The detail's cursor continues the first section where the detail stopped.
    detail = (await client.get(f"{MERCHANTS_URL}/big-menu")).json()["sections"][0]
    rest = await client.get(
        url, params={"section_id": str(first.id), "cursor": detail["next_cursor"]}
    )
    assert len(rest.json()["items"]) == 5
    assert {i["id"] for i in rest.json()["items"]}.isdisjoint({p["id"] for p in detail["products"]})


async def test_whole_menu_without_a_section(
    client: AsyncClient, menu: tuple[Merchant, MenuSection, MenuSection]
) -> None:
    pages = await all_pages(client, f"{MERCHANTS_URL}/big-menu/products", {"limit": 50})

    assert [len(p) for p in pages] == [50, 20]


async def test_limit_above_50_is_a_validation_error(
    client: AsyncClient, menu: tuple[Merchant, MenuSection, MenuSection]
) -> None:
    response = await client.get(f"{MERCHANTS_URL}/big-menu/products", params={"limit": 51})

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


@pytest.mark.parametrize("cursor", ["not-a-cursor", "WzEsMl0", "eyJhIjoxfQ"])
async def test_a_forged_cursor_is_refused(
    client: AsyncClient, menu: tuple[Merchant, MenuSection, MenuSection], cursor: str
) -> None:
    response = await client.get(f"{MERCHANTS_URL}/big-menu/products", params={"cursor": cursor})

    assert response.status_code == 422
    assert error_code(response) == "INVALID_CURSOR"


async def test_products_of_an_unknown_merchant_are_not_found(client: AsyncClient) -> None:
    response = await client.get(f"{MERCHANTS_URL}/nobody-here/products")

    assert response.status_code == 404
    assert error_code(response) == "MERCHANT_NOT_FOUND"


async def test_a_2000_product_merchant_answers_within_300_ms(
    client: AsyncClient, db_session: AsyncSession, owner: User
) -> None:
    merchant = await insert_merchant(db_session, owner, slug="huge-menu", hours=ALL_DAY)
    for n in range(10):
        section = await insert_section(db_session, merchant, f"Section {n}", sort_order=n)
        await bulk_products(db_session, section, 200, f"Item {n}")
    await db_session.execute(text("ANALYZE products"))
    detail_url = f"{MERCHANTS_URL}/huge-menu"
    products_url = f"{detail_url}/products"
    await client.get(detail_url)  # warm up: first-request costs are not the menu's

    timings = []
    for url, params in [(detail_url, {}), (products_url, {"limit": 50})]:
        started = clock.perf_counter()
        response = await client.get(url, params=params)
        timings.append(clock.perf_counter() - started)
        assert response.status_code == 200

    assert (
        sum(s["product_count"] for s in (await client.get(detail_url)).json()["sections"]) == 2000
    )
    assert max(timings) < 0.3, timings


# ---------------------------------------------------------------------------
# Slug backfill (migration d4e6f8a0b2c3)


def load_migration() -> ModuleType:
    spec = importlib.util.spec_from_file_location("slug_backfill", MIGRATION)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_unique_slug_adds_a_number_on_a_clash() -> None:
    migration = load_migration()
    taken = {"adama-burger", "adama-burger-2"}

    assert migration.unique_slug("Adama Burger!", taken) == "adama-burger-3"
    assert migration.unique_slug("Juice Corner", taken) == "juice-corner"
    assert migration.unique_slug("ቡና ቤት", set()) == "merchant-2"


async def test_backfill_gives_every_merchant_a_unique_slug(
    db_session: AsyncSession, owner: User
) -> None:
    keep = await insert_merchant(db_session, owner, name="Adama Burger", slug="adama-burger")
    first = await insert_merchant(db_session, owner, name="Adama Burger")
    second = await insert_merchant(db_session, owner, name="adama  burger")
    amharic = await insert_merchant(db_session, owner, name="ቡና ቤት")
    ids = [first.id, second.id, amharic.id]
    await db_session.execute(update(Merchant).where(Merchant.id.in_(ids)).values(slug=None))

    migration = load_migration()
    count = await db_session.run_sync(lambda s: migration.backfill_slugs(s.connection()))

    assert count >= 3
    slugs = {}
    for merchant in (keep, first, second, amharic):
        await db_session.refresh(merchant)
        slugs[merchant.id] = merchant.slug
    assert slugs[keep.id] == "adama-burger"
    assert (slugs[first.id], slugs[second.id]) == ("adama-burger-2", "adama-burger-3")
    assert (slugs[amharic.id] or "").startswith("merchant-")
    # Running it again changes nothing.
    assert await db_session.run_sync(lambda s: migration.backfill_slugs(s.connection())) == 0
