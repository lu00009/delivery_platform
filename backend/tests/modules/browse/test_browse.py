"""Public browsing: GET /merchants, GET /merchants/{id_or_slug}, GET /search."""

from collections.abc import Callable
from datetime import UTC, datetime, time
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.modules.browse.router import utc_now
from app.modules.browse.service import local_now
from app.modules.merchants.models import (
    Merchant,
    MerchantCategory,
    MerchantCategorySetting,
    MerchantStatus,
)
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.catalog.helpers import (
    ADAMA,
    API,
    error_code,
    insert_merchant,
    insert_option_group,
    insert_product,
    insert_section,
)

MERCHANTS_URL = f"{API}/merchants"
SEARCH_URL = f"{API}/search"
HERE = {"lat": ADAMA[0], "lng": ADAMA[1]}

# Wednesday 9 December 2026, 10:00 in Adama (UTC+3).
WEDNESDAY = 2
WEDNESDAY_10_00 = datetime(2026, 12, 9, 7, 0, tzinfo=UTC)
ALL_DAY = (time(0, 0), time(23, 59))
DAYTIME = (time(8, 0), time(22, 0))

SetNow = Callable[[datetime], None]


@pytest.fixture
def set_now(app: FastAPI) -> SetNow:
    def set_clock(value: datetime) -> None:
        app.dependency_overrides[utc_now] = lambda: value

    set_clock(WEDNESDAY_10_00)
    return set_clock


@pytest.fixture
async def owner(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.MERCHANT_OWNER)


def every_day(span: tuple[time, time] | None) -> dict[int, tuple[time, time] | None]:
    return dict.fromkeys(range(7), span)


def names(response_items: list[dict[str, object]]) -> list[object]:
    return [item["name"] for item in response_items]


# ---------------------------------------------------------------------------
# Local time


@pytest.mark.parametrize(
    ("utc", "weekday", "local"),
    [
        (datetime(2026, 12, 9, 7, 0, tzinfo=UTC), 2, time(10, 0)),
        # 22:30 UTC on Wednesday is already 01:30 on Thursday in Adama.
        (datetime(2026, 12, 9, 22, 30, tzinfo=UTC), 3, time(1, 30)),
        # Sunday 23:00 local; previous weekday wraps to Saturday.
        (datetime(2026, 12, 13, 20, 0, tzinfo=UTC), 6, time(23, 0)),
    ],
)
def test_local_now(utc: datetime, weekday: int, local: time) -> None:
    now = local_now(utc)

    assert (now.weekday, now.time) == (weekday, local)


def test_previous_weekday_wraps_from_monday_to_sunday() -> None:
    assert local_now(datetime(2026, 12, 7, 7, 0, tzinfo=UTC)).previous_weekday == 6


# ---------------------------------------------------------------------------
# GET /merchants


async def test_lists_only_approved_merchants_within_15_km(
    client: AsyncClient, db_session: AsyncSession, owner: User, set_now: SetNow
) -> None:
    await insert_merchant(db_session, owner, name="Near", latitude=8.5490, longitude=39.2700)
    await insert_merchant(db_session, owner, name="Edge", latitude=8.6650, longitude=39.2700)
    await insert_merchant(db_session, owner, name="Outside", latitude=8.6800, longitude=39.2700)
    await insert_merchant(db_session, owner, name="Addis", latitude=9.0300, longitude=38.7400)
    for status in (MerchantStatus.DRAFT, MerchantStatus.SUBMITTED, MerchantStatus.SUSPENDED):
        await insert_merchant(db_session, owner, name=status.value, status=status)

    response = await client.get(MERCHANTS_URL, params=HERE)

    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert names(items) == ["Near", "Edge"]
    # 0.009 degrees of latitude is about 995 m; 0.125 degrees about 13.8 km.
    assert items[0]["distance_m"] == pytest.approx(995, abs=5)
    assert 13_000 < items[1]["distance_m"] < 15_000


async def test_no_authentication_needed_and_card_fields(
    client: AsyncClient, db_session: AsyncSession, owner: User, set_now: SetNow
) -> None:
    merchant = await insert_merchant(
        db_session, owner, slug="adama-burger-house", rating_avg=4.5, rating_count=12
    )

    response = await client.get(MERCHANTS_URL, params=HERE)

    (card,) = response.json()["items"]
    assert card["id"] == str(merchant.id)
    assert card["slug"] == "adama-burger-house"
    assert card["category"] == "food"
    assert card["latitude"] == pytest.approx(ADAMA[0])
    assert card["rating_avg"] == 4.5 and card["rating_count"] == 12
    assert card["distance_m"] == 0
    assert "owner_user_id" not in card and "commission_rate_bps" not in card


async def test_open_merchant_is_open_now(
    client: AsyncClient, db_session: AsyncSession, owner: User, set_now: SetNow
) -> None:
    await insert_merchant(db_session, owner, hours=every_day(DAYTIME), is_open=True)

    response = await client.get(MERCHANTS_URL, params=HERE)

    assert response.json()["items"][0]["is_open_now"] is True


async def test_closed_merchant_shows_is_open_now_false(
    client: AsyncClient, db_session: AsyncSession, owner: User, set_now: SetNow
) -> None:
    """Inside opening hours, but the owner switched the merchant closed."""
    await insert_merchant(db_session, owner, hours=every_day(DAYTIME), is_open=False)

    response = await client.get(MERCHANTS_URL, params=HERE)

    assert response.json()["items"][0]["is_open_now"] is False


@pytest.mark.parametrize(
    ("hours", "expected"),
    [
        ({WEDNESDAY: None}, False),  # closed today
        ({}, False),  # no hours set
        ({WEDNESDAY: (time(11, 0), time(22, 0))}, False),  # not open yet
        ({WEDNESDAY: (time(7, 0), time(10, 0))}, False),  # closed at 10:00 sharp
        ({WEDNESDAY: (time(10, 0), time(18, 0))}, True),  # opens at 10:00 sharp
        ({WEDNESDAY - 1: DAYTIME}, False),  # yesterday's hours only
        ({WEDNESDAY: (time(9, 0), time(1, 0))}, True),  # open past midnight, started today
        ({WEDNESDAY - 1: (time(22, 0), time(11, 0))}, True),  # yesterday's late shift
        ({WEDNESDAY - 1: (time(22, 0), time(9, 0))}, False),  # yesterday's shift ended
    ],
)
async def test_is_open_now_follows_hours_in_addis_ababa(
    client: AsyncClient,
    db_session: AsyncSession,
    owner: User,
    set_now: SetNow,
    hours: dict[int, tuple[time, time] | None],
    expected: bool,
) -> None:
    await insert_merchant(db_session, owner, hours=hours, is_open=True)

    response = await client.get(MERCHANTS_URL, params=HERE)

    assert response.json()["items"][0]["is_open_now"] is expected


async def test_is_open_now_uses_local_date_after_utc_midnight_shift(
    client: AsyncClient, db_session: AsyncSession, owner: User, set_now: SetNow
) -> None:
    # 21:30 UTC Wednesday = 00:30 Thursday in Adama: Thursday's hours apply.
    set_now(datetime(2026, 12, 9, 21, 30, tzinfo=UTC))
    await insert_merchant(
        db_session,
        owner,
        hours={WEDNESDAY: (time(8, 0), time(23, 0)), WEDNESDAY + 1: ALL_DAY},
    )

    response = await client.get(MERCHANTS_URL, params=HERE)

    assert response.json()["items"][0]["is_open_now"] is True


async def test_open_now_filter(
    client: AsyncClient, db_session: AsyncSession, owner: User, set_now: SetNow
) -> None:
    await insert_merchant(db_session, owner, name="Open", hours=every_day(DAYTIME))
    await insert_merchant(
        db_session, owner, name="Switched off", hours=every_day(DAYTIME), is_open=False
    )
    await insert_merchant(db_session, owner, name="Closed today", hours={WEDNESDAY: None})

    response = await client.get(MERCHANTS_URL, params={**HERE, "open_now": "true"})

    assert names(response.json()["items"]) == ["Open"]


async def test_category_filter(
    client: AsyncClient, db_session: AsyncSession, owner: User, set_now: SetNow
) -> None:
    await insert_merchant(db_session, owner, name="Food")
    await insert_merchant(db_session, owner, name="Pharma", category=MerchantCategory.PHARMACY)

    response = await client.get(MERCHANTS_URL, params={**HERE, "category": "pharmacy"})

    assert names(response.json()["items"]) == ["Pharma"]


async def test_q_matches_merchant_names_with_typos(
    client: AsyncClient, db_session: AsyncSession, owner: User, set_now: SetNow
) -> None:
    await insert_merchant(db_session, owner, name="Adama Burger House")
    await insert_merchant(db_session, owner, name="Nafyad Grocery")

    response = await client.get(MERCHANTS_URL, params={**HERE, "q": "burgr"})

    assert names(response.json()["items"]) == ["Adama Burger House"]


async def test_sort_by_rating(
    client: AsyncClient, db_session: AsyncSession, owner: User, set_now: SetNow
) -> None:
    await insert_merchant(db_session, owner, name="Unrated", latitude=8.5401)
    await insert_merchant(
        db_session, owner, name="Good", rating_avg=4.2, rating_count=5, latitude=8.5410
    )
    await insert_merchant(
        db_session, owner, name="Best", rating_avg=4.9, rating_count=3, latitude=8.5450
    )

    by_rating = await client.get(MERCHANTS_URL, params={**HERE, "sort": "rating"})
    by_distance = await client.get(MERCHANTS_URL, params=HERE)

    assert names(by_rating.json()["items"]) == ["Best", "Good", "Unrated"]
    assert names(by_distance.json()["items"]) == ["Unrated", "Good", "Best"]


async def test_pagination(
    client: AsyncClient, db_session: AsyncSession, owner: User, set_now: SetNow
) -> None:
    for i in range(5):
        await insert_merchant(db_session, owner, name=f"M{i}", latitude=ADAMA[0] + i * 0.001)

    first = await client.get(MERCHANTS_URL, params={**HERE, "page_size": 2})
    last = await client.get(MERCHANTS_URL, params={**HERE, "page_size": 2, "page": 3})

    assert names(first.json()["items"]) == ["M0", "M1"]
    assert first.json()["has_next"] is True
    assert names(last.json()["items"]) == ["M4"]
    assert last.json()["has_next"] is False


@pytest.mark.parametrize(
    "params",
    [
        {"lng": 39.27},
        {"lat": 8.54},
        {**HERE, "lat": 91},
        {**HERE, "page_size": 51},
        {**HERE, "page": 0},
        {**HERE, "sort": "price"},
        {**HERE, "category": "electronics"},
        {**HERE, "q": " a "},
    ],
)
async def test_list_validation_errors(client: AsyncClient, params: dict[str, Any]) -> None:
    response = await client.get(MERCHANTS_URL, params=params)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


# ---------------------------------------------------------------------------
# GET /merchants/{id_or_slug}


@pytest.fixture
async def menu_merchant(db_session: AsyncSession, owner: User) -> Merchant:
    """A merchant with every kind of product the public must or must not see."""
    merchant = await insert_merchant(
        db_session,
        owner,
        name="Medhin Pharmacy",
        slug="medhin-pharmacy",
        category=MerchantCategory.PHARMACY,
        hours=every_day(DAYTIME),
    )
    main = await insert_section(db_session, merchant, "Main", sort_order=0)
    empty = await insert_section(db_session, merchant, "Only hidden things", sort_order=1)
    await insert_product(db_session, main, "Paracetamol", sort_order=1)
    vitamin = await insert_product(db_session, main, "Vitamin C", sort_order=0, stock_qty=4)
    await insert_option_group(
        db_session,
        vitamin,
        "Pack",
        options=(("10 tablets", 0, True), ("20 tablets", 9000, True), ("50 tablets", 20000, False)),
    )
    await insert_product(db_session, main, "Amoxicillin", requires_prescription=True)
    await insert_product(db_session, empty, "Unavailable", is_available=False)
    await insert_product(db_session, empty, "Inactive", is_active=False)
    await insert_product(db_session, empty, "Sold out", stock_qty=0)
    return merchant


async def test_detail_by_slug_shows_only_available_products(
    client: AsyncClient, menu_merchant: Merchant, set_now: SetNow
) -> None:
    response = await client.get(f"{MERCHANTS_URL}/medhin-pharmacy")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["id"] == str(menu_merchant.id)
    assert body["is_open_now"] is True
    assert body["distance_m"] is None
    assert len(body["hours"]) == 7
    (section,) = body["sections"]
    assert section["name"] == "Main"
    assert names(section["products"]) == ["Vitamin C", "Paracetamol"]
    (group,) = section["products"][0]["option_groups"]
    assert [o["name"] for o in group["options"]] == ["10 tablets", "20 tablets"]


async def test_detail_by_id_with_distance(
    client: AsyncClient, menu_merchant: Merchant, set_now: SetNow
) -> None:
    response = await client.get(
        f"{MERCHANTS_URL}/{menu_merchant.id}", params={"lat": 8.5490, "lng": ADAMA[1]}
    )

    assert response.status_code == 200
    assert response.json()["distance_m"] == pytest.approx(995, abs=5)


async def test_detail_shows_prescription_products_when_enabled(
    client: AsyncClient,
    app: FastAPI,
    settings: Settings,
    menu_merchant: Merchant,
    set_now: SetNow,
) -> None:
    enabled = settings.model_copy(update={"public_prescription_products_enabled": True})
    app.dependency_overrides[get_settings] = lambda: enabled

    response = await client.get(f"{MERCHANTS_URL}/medhin-pharmacy")

    products = response.json()["sections"][0]["products"]
    assert "Amoxicillin" in names(products)
    assert next(p for p in products if p["name"] == "Amoxicillin")["requires_prescription"]


async def test_detail_of_closed_merchant(
    client: AsyncClient, db_session: AsyncSession, owner: User, set_now: SetNow
) -> None:
    await insert_merchant(db_session, owner, slug="closed-place", hours={WEDNESDAY: None})

    response = await client.get(f"{MERCHANTS_URL}/closed-place")

    assert response.status_code == 200
    assert response.json()["is_open_now"] is False
    assert response.json()["sections"] == []


@pytest.mark.parametrize(
    "status", [MerchantStatus.DRAFT, MerchantStatus.SUBMITTED, MerchantStatus.SUSPENDED]
)
async def test_detail_of_unlisted_merchant_is_not_found(
    client: AsyncClient,
    db_session: AsyncSession,
    owner: User,
    set_now: SetNow,
    status: MerchantStatus,
) -> None:
    merchant = await insert_merchant(db_session, owner, slug="not-yet", status=status)

    by_slug = await client.get(f"{MERCHANTS_URL}/not-yet")
    by_id = await client.get(f"{MERCHANTS_URL}/{merchant.id}")

    assert by_slug.status_code == by_id.status_code == 404
    assert error_code(by_slug) == "MERCHANT_NOT_FOUND"


async def test_detail_unknown_slug(client: AsyncClient, set_now: SetNow) -> None:
    response = await client.get(f"{MERCHANTS_URL}/no-such-place")

    assert response.status_code == 404


async def test_detail_validation_error(client: AsyncClient, set_now: SetNow) -> None:
    response = await client.get(f"{MERCHANTS_URL}/some-place", params={"lat": "north"})

    assert response.status_code == 422


# ---------------------------------------------------------------------------
# GET /search


@pytest.fixture
async def search_data(db_session: AsyncSession, owner: User) -> None:
    burgers = await insert_merchant(db_session, owner, name="Adama Burger House")
    grill = await insert_section(db_session, burgers, "Grill")
    await insert_product(db_session, grill, "Classic Beef Burger")
    await insert_product(db_session, grill, "Chicken Burger", is_available=False)
    await insert_product(
        db_session, grill, "House Special", description="Double patty with lettuce"
    )
    await insert_product(db_session, grill, "Mango Juice")

    pharmacy = await insert_merchant(
        db_session, owner, name="Medhin Pharmacy", category=MerchantCategory.PHARMACY
    )
    shelf = await insert_section(db_session, pharmacy, "Shelf")
    await insert_product(db_session, shelf, "Burger-flavoured lozenges", requires_prescription=True)

    far = await insert_merchant(
        db_session, owner, name="Addis Burger", latitude=9.03, longitude=38.74
    )
    await insert_product(db_session, await insert_section(db_session, far), "Addis Burger Deluxe")

    hidden = await insert_merchant(
        db_session, owner, name="Draft Burgers", status=MerchantStatus.DRAFT
    )
    await insert_product(db_session, await insert_section(db_session, hidden), "Draft Burger")


async def test_search_finds_burger_from_typo(
    client: AsyncClient, search_data: None, set_now: SetNow
) -> None:
    response = await client.get(SEARCH_URL, params={**HERE, "q": "burgr"})

    assert response.status_code == 200, response.text
    body = response.json()
    assert names(body["merchants"]) == ["Adama Burger House"]
    assert names(body["products"]) == ["Classic Beef Burger"]
    hit = body["products"][0]
    assert hit["merchant"]["name"] == "Adama Burger House"
    assert hit["merchant"]["distance_m"] == 0
    assert hit["price_santim"] == 25000


async def test_cards_and_hits_use_small_images_and_the_store_page_the_full_cover(
    client: AsyncClient, db_session: AsyncSession, owner: User, set_now: SetNow
) -> None:
    merchant = await insert_merchant(db_session, owner, name="Photo Burgers", slug="photo")
    merchant.logo_key, merchant.cover_key = "merchant-logos/l_t.webp", "merchant-logos/c_t.webp"
    section = await insert_section(db_session, merchant)
    await insert_product(db_session, section, "Photo Burger", image_keys=["product-images/p_t.jpg"])

    found = (await client.get(SEARCH_URL, params={**HERE, "q": "photo"})).json()
    detail = (await client.get(f"{API}/merchants/photo")).json()

    base = "https://storage.test/public"
    [card], [hit] = found["merchants"], found["products"]
    assert card["logo_url"] == f"{base}/merchant-logos/l_t_small.webp"
    assert card["cover_url"] == f"{base}/merchant-logos/c_t_small.webp"
    assert hit["thumbnail_url"] == f"{base}/product-images/p_t_small.jpg"
    assert hit["image_urls"] == [f"{base}/product-images/p_t.jpg"]
    assert detail["logo_url"] == card["logo_url"]
    assert detail["cover_url"] == f"{base}/merchant-logos/c_t.webp"


async def test_search_matches_descriptions(
    client: AsyncClient, search_data: None, set_now: SetNow
) -> None:
    response = await client.get(SEARCH_URL, params={**HERE, "q": "lettuce"})

    assert names(response.json()["products"]) == ["House Special"]


async def test_search_hides_prescription_products_unless_enabled(
    client: AsyncClient,
    app: FastAPI,
    settings: Settings,
    search_data: None,
    set_now: SetNow,
) -> None:
    hidden = await client.get(SEARCH_URL, params={**HERE, "q": "lozenges"})
    app.dependency_overrides[get_settings] = lambda: settings.model_copy(
        update={"public_prescription_products_enabled": True}
    )
    shown = await client.get(SEARCH_URL, params={**HERE, "q": "lozenges"})

    assert hidden.json()["products"] == []
    assert names(shown.json()["products"]) == ["Burger-flavoured lozenges"]


async def test_search_limits_each_group_to_20(
    client: AsyncClient, db_session: AsyncSession, owner: User, set_now: SetNow
) -> None:
    for i in range(22):
        merchant = await insert_merchant(db_session, owner, name=f"Burger Spot {i}")
        await insert_product(db_session, await insert_section(db_session, merchant), "Burger")

    response = await client.get(SEARCH_URL, params={**HERE, "q": "burger"})

    assert len(response.json()["merchants"]) == 20
    assert len(response.json()["products"]) == 20


async def test_search_unrelated_query_finds_nothing(
    client: AsyncClient, search_data: None, set_now: SetNow
) -> None:
    response = await client.get(SEARCH_URL, params={**HERE, "q": "bread"})

    assert response.json() == {"merchants": [], "products": []}


@pytest.mark.parametrize(
    "params",
    [{"q": "burger"}, {**HERE}, {**HERE, "q": "b"}, {**HERE, "q": "x" * 101}],
)
async def test_search_validation_errors(client: AsyncClient, params: dict[str, Any]) -> None:
    response = await client.get(SEARCH_URL, params=params)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_switched_off_category_is_not_listed(
    client: AsyncClient, db_session: AsyncSession, owner: User, set_now: SetNow
) -> None:
    await insert_merchant(db_session, owner, name="Burgers")
    await insert_merchant(db_session, owner, name="Pills", category=MerchantCategory.PHARMACY)
    db_session.add(MerchantCategorySetting(category=MerchantCategory.PHARMACY, is_active=False))
    await db_session.flush()

    response = await client.get(MERCHANTS_URL, params=HERE)

    assert names(response.json()["items"]) == ["Burgers"]
