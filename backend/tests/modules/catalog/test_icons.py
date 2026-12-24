"""Automatic item icons: the keyword table and the icon on every response."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.icons import (
    MERCHANT_CATEGORY_DEFAULTS,
    IconKey,
    load_keywords,
    match_icon,
    order_item_icon,
)
from app.modules.catalog.models import MenuSection, PlatformCategory
from app.modules.merchants.models import Merchant, MerchantCategory
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.catalog.helpers import (
    ADAMA,
    ADMIN_CATEGORIES_URL,
    API,
    CATEGORIES_URL,
    catalog_url,
    error_code,
    insert_category,
    insert_merchant,
    insert_product,
    insert_section,
)

AuthHeaders = Callable[[User], dict[str, str]]


# ---------------------------------------------------------------------------
# Keywords


@pytest.mark.parametrize(
    ("name", "icon"),
    [
        ("Classic Burger", "burger"),
        ("CLASSIC BURGER", "burger"),
        ("Cheese Burger", "burger"),
        ("Chicken Burger", "burger"),
        ("ልዩ በርገር", "burger"),
        ("Cheese Pizza", "pizza"),
        ("Macchiato", "coffee"),
        ("ቡና", "coffee"),
        ("ማኪያቶ", "coffee"),
        ("Avocado Juice", "juice"),
        ("ማንጎ ጁስ", "juice"),
        ("Avocado, 1 kg", "fruits"),
        ("Spicy Kitfo Special", "kitfo"),
        ("ሽሮ", "shiro-stew"),
        ("Shiro Wat · ሽሮ ወጥ", "shiro-stew"),
        ("Fasting Beyaynetu", "injera-combo"),
        ("Chocolate cake", "cake-dessert"),
        ("Chocolate ice cream", "ice-cream"),
        ("Vitamin C 1000 mg, 20 tablets", "vitamins"),
        ("Baby shampoo", "baby-care"),
        ("Hand-sanitizer 250 ml", "hygiene"),
        ("Mi'eessituu", "oil-spices"),
        # Whole words only.
        ("Teaspoon", None),
        ("Hamburgerish", None),
        ("Mystery item", None),
        ("", None),
    ],
)
def test_match_icon(name: str, icon: str | None) -> None:
    assert match_icon(name) == icon


def test_every_keyword_finds_its_own_icon() -> None:
    for words, icon in load_keywords().items():
        assert match_icon(" ".join(words)) is icon, words


@pytest.mark.parametrize(
    "table",
    [
        {"spaceship": {"en": ["rocket"]}},
        {"burger": {"en": ["bun"]}, "bakery-bread": {"en": ["Bun"]}},
        {"burger": {"en": ["!"]}},
    ],
)
def test_a_wrong_keyword_table_is_refused(tmp_path: Path, table: dict[str, Any]) -> None:
    path = tmp_path / "keywords.json"
    path.write_text(json.dumps(table), encoding="utf-8")

    with pytest.raises(ValueError):
        load_keywords(path)


def test_every_merchant_category_has_a_default() -> None:
    assert set(MERCHANT_CATEGORY_DEFAULTS) == set(MerchantCategory)


def test_order_lines_from_before_icons_go_by_their_name() -> None:
    assert order_item_icon(None, "Special burger") is IconKey.BURGER
    assert order_item_icon(None, "Mystery item") is IconKey.ITEM_DEFAULT
    assert order_item_icon(IconKey.TIBS, "Special burger") is IconKey.TIBS


# ---------------------------------------------------------------------------
# Products


@pytest.fixture
async def owner(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.MERCHANT_OWNER)


@pytest.fixture
def owner_headers(owner: User, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(owner)


@pytest.fixture
async def store(db_session: AsyncSession, owner: User) -> Merchant:
    return await insert_merchant(db_session, owner, name="Test Store")


@pytest.fixture
async def section(db_session: AsyncSession, store: Merchant) -> MenuSection:
    return await insert_section(db_session, store, name="Menu")


def product_body(section: MenuSection, name: str, **fields: Any) -> dict[str, Any]:
    return {"section_id": str(section.id), "name": name, "price_santim": 10_000, **fields}


async def test_products_without_a_photo_get_an_icon_everywhere(
    client: AsyncClient,
    store: Merchant,
    section: MenuSection,
    owner_headers: dict[str, str],
) -> None:
    expected = {
        "Cheese Burger": "burger",
        "Macchiato": "coffee",
        "ሽሮ": "shiro-stew",
        "Mystery item": "food-default",
    }
    ids = {}
    for name, icon in expected.items():
        response = await client.post(
            catalog_url(store.id, "products"),
            json=product_body(section, name),
            headers=owner_headers,
        )
        assert response.status_code == 201, response.text
        body = response.json()
        assert (body["icon_key"], body["suggested_icon_key"]) == (icon, icon)
        assert body["icon_is_auto"] is True
        ids[name] = body["id"]

    menu = (await client.get(f"{API}/merchants/{store.id}")).json()
    assert {p["name"]: p["icon_key"] for p in menu["sections"][0]["products"]} == expected
    page = (await client.get(f"{API}/merchants/{store.id}/products")).json()
    assert {p["name"]: p["icon_key"] for p in page["items"]} == expected
    detail = (await client.get(f"{API}/products/{ids['Macchiato']}")).json()
    assert detail["icon_key"] == "coffee"
    hits = await client.get(
        f"{API}/search", params={"q": "macchiato", "lat": ADAMA[0], "lng": ADAMA[1]}
    )
    assert [p["icon_key"] for p in hits.json()["products"]] == ["coffee"]


async def _icons(
    client: AsyncClient, headers: dict[str, str], store: Merchant, product_id: object
) -> tuple[str, str, bool]:
    body = (
        await client.get(catalog_url(store.id, f"products/{product_id}"), headers=headers)
    ).json()
    return body["icon_key"], body["suggested_icon_key"], body["icon_is_auto"]


async def test_the_order_of_the_rules(
    client: AsyncClient,
    db_session: AsyncSession,
    store: Merchant,
    owner_headers: dict[str, str],
) -> None:
    plain = await insert_section(db_session, store, name="Specials")
    drinks = await insert_section(db_session, store, name="Fresh Juices")
    category = await insert_category(db_session, "local")
    category.icon_key = IconKey.TIBS
    await db_session.flush()

    async def icon(section: MenuSection, name: str, **fields: Any) -> tuple[str, str, bool]:
        product = await insert_product(db_session, section, name=name, **fields)
        return await _icons(client, owner_headers, store, product.id)

    assert await icon(drinks, "Macchiato") == ("coffee", "coffee", True)
    assert await icon(drinks, "House mix", platform_category_id=category.id) == (
        "juice",
        "juice",
        True,
    )
    assert await icon(plain, "House mix", platform_category_id=category.id) == (
        "tibs",
        "tibs",
        True,
    )
    assert await icon(plain, "House mix") == ("food-default", "food-default", True)
    assert await icon(drinks, "Classic Burger", icon_key=IconKey.PIZZA) == (
        "pizza",
        "burger",
        False,
    )


@pytest.mark.parametrize(
    ("category", "icon"),
    [
        (MerchantCategory.PHARMACY, "pharmacy-default"),
        (MerchantCategory.GROCERY_SHOP, "grocery-default"),
        (MerchantCategory.FOOD, "food-default"),
    ],
)
async def test_unknown_names_use_the_merchant_default(
    client: AsyncClient,
    db_session: AsyncSession,
    owner: User,
    owner_headers: dict[str, str],
    category: MerchantCategory,
    icon: str,
) -> None:
    store = await insert_merchant(db_session, owner, category=category)
    section = await insert_section(db_session, store, name="Shelf 1")
    product = await insert_product(db_session, section, name="Mystery item")

    assert await _icons(client, owner_headers, store, product.id) == (icon, icon, True)


async def test_a_merchant_chooses_and_resets_the_icon(
    client: AsyncClient,
    db_session: AsyncSession,
    store: Merchant,
    section: MenuSection,
    owner_headers: dict[str, str],
) -> None:
    product = await insert_product(db_session, section, name="Classic Burger")
    url = catalog_url(store.id, f"products/{product.id}")

    chosen = await client.patch(url, json={"icon_key": "sandwich"}, headers=owner_headers)
    assert chosen.status_code == 200, chosen.text
    assert chosen.json()["icon_key"] == "sandwich"
    assert chosen.json()["suggested_icon_key"] == "burger"
    assert chosen.json()["icon_is_auto"] is False

    reset = await client.patch(url, json={"icon_key": None}, headers=owner_headers)
    assert (reset.json()["icon_key"], reset.json()["icon_is_auto"]) == ("burger", True)

    renamed = await client.patch(url, json={"name": "Classic Pizza"}, headers=owner_headers)
    assert renamed.json()["icon_key"] == "pizza"

    unknown = await client.patch(url, json={"icon_key": "spaceship"}, headers=owner_headers)
    assert unknown.status_code == 422
    assert error_code(unknown) == "VALIDATION_FAILED"


async def test_only_the_store_can_change_the_icon(
    client: AsyncClient,
    db_session: AsyncSession,
    store: Merchant,
    section: MenuSection,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
) -> None:
    product = await insert_product(db_session, section, name="Classic Burger")
    url = catalog_url(store.id, f"products/{product.id}")
    other = await user_factory(role=UserRole.MERCHANT_OWNER)
    customer = await user_factory(role=UserRole.CUSTOMER)

    body = {"icon_key": "pizza"}
    assert (await client.patch(url, json=body)).status_code == 401
    assert (await client.patch(url, json=body, headers=auth_headers(customer))).status_code == 403
    assert (await client.patch(url, json=body, headers=auth_headers(other))).status_code == 404


# ---------------------------------------------------------------------------
# Platform categories


@pytest.fixture
async def admin_headers(user_factory: UserFactory, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(await user_factory(role=UserRole.ADMIN))


def category_body(**fields: Any) -> dict[str, Any]:
    return {
        "name_en": "Hot drinks",
        "name_am": "ትኩስ",
        "name_om": "Ho'aa",
        "slug": "hot",
        "merchant_category": "food",
        **fields,
    }


async def test_an_admin_picks_the_category_icon(
    client: AsyncClient, admin_headers: dict[str, str]
) -> None:
    created = await client.post(
        ADMIN_CATEGORIES_URL, json=category_body(icon_key="coffee"), headers=admin_headers
    )
    assert created.status_code == 201, created.text
    assert created.json()["icon_key"] == "coffee"

    url = f"{ADMIN_CATEGORIES_URL}/{created.json()['id']}"
    updated = await client.patch(url, json={"icon_key": "juice"}, headers=admin_headers)
    assert updated.json()["icon_key"] == "juice"
    tree = (await client.get(CATEGORIES_URL)).json()
    assert [c["icon_key"] for c in tree["items"]] == ["juice"]


async def test_an_active_category_always_has_an_icon(
    client: AsyncClient, db_session: AsyncSession, admin_headers: dict[str, str]
) -> None:
    refused = await client.post(
        ADMIN_CATEGORIES_URL, json=category_body(icon_key=None), headers=admin_headers
    )
    assert refused.status_code == 422
    assert error_code(refused) == "CATEGORY_ICON_REQUIRED"

    # Left out (clients without a picker yet): picked from the names, else the default.
    named = await client.post(ADMIN_CATEGORIES_URL, json=category_body(), headers=admin_headers)
    assert named.json()["icon_key"] == "soft-drink"
    unnamed = await client.post(
        ADMIN_CATEGORIES_URL,
        json=category_body(name_en="Other", slug="other", merchant_category="pharmacy"),
        headers=admin_headers,
    )
    assert unnamed.json()["icon_key"] == "pharmacy-default"

    removed = await client.patch(
        f"{ADMIN_CATEGORIES_URL}/{named.json()['id']}",
        json={"icon_key": None},
        headers=admin_headers,
    )
    assert removed.status_code == 422
    assert error_code(removed) == "CATEGORY_ICON_REQUIRED"


async def test_activating_a_category_gives_it_an_icon(
    client: AsyncClient, db_session: AsyncSession, admin_headers: dict[str, str]
) -> None:
    inactive = await client.post(
        ADMIN_CATEGORIES_URL,
        json=category_body(is_active=False, icon_key=None),
        headers=admin_headers,
    )
    assert inactive.status_code == 201
    assert inactive.json()["icon_key"] is None

    url = f"{ADMIN_CATEGORIES_URL}/{inactive.json()['id']}"
    active = await client.patch(url, json={"is_active": True}, headers=admin_headers)
    assert active.json()["icon_key"] == "soft-drink"


async def test_the_public_tree_has_an_icon_even_without_a_stored_one(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    category: PlatformCategory = await insert_category(db_session, "legacy")
    assert category.icon_key is None

    tree = (await client.get(CATEGORIES_URL)).json()

    assert [c["icon_key"] for c in tree["items"]] == ["food-default"]


async def test_unknown_category_icon_is_refused(
    client: AsyncClient, admin_headers: dict[str, str]
) -> None:
    response = await client.post(
        ADMIN_CATEGORIES_URL, json=category_body(icon_key="spaceship"), headers=admin_headers
    )
    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"
