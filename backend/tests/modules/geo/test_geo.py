"""GET /geo/search, GET /geo/reverse and the admin landmarks."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient, Response
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.geocoder import FakeGeocoder, GeocodedPlace, GeocoderError, get_geocoder
from app.modules.addresses.models import Address, AddressLabel
from app.modules.addresses.repository import point
from app.modules.audit.models import AuditLog
from app.modules.geo import repository
from app.modules.geo.models import Landmark, LandmarkCategory
from app.modules.users.models import Language, User, UserRole
from tests.factories import UserFactory
from tests.modules.ledger.test_reconciliation import insert_priced_parcel
from tests.modules.orders.helpers import insert_order, insert_parties
from tests.modules.zones.test_zones import insert_zone

SEARCH_URL = "/api/v1/geo/search"
REVERSE_URL = "/api/v1/geo/reverse"
ADMIN_URL = "/api/v1/admin/landmarks"
CENTRE = {"lat": 8.54, "lng": 39.27}

AuthHeaders = Callable[[User], dict[str, str]]


async def insert_landmark(
    session: AsyncSession,
    name_en: str = "Adama University",
    *,
    latitude: float = 8.5634,
    longitude: float = 39.2898,
    **fields: Any,
) -> Landmark:
    values: dict[str, Any] = {"category": LandmarkCategory.UNIVERSITY, "aliases": []}
    return await repository.save(
        session,
        Landmark(name_en=name_en, location=point(latitude, longitude), **(values | fields)),
    )


def error_code(response: Response) -> str:
    code: str = response.json()["error"]["code"]
    return code


def names(response: Response) -> list[str]:
    assert response.status_code == 200, response.text
    return [item["name"] for item in response.json()["items"]]


@pytest.fixture
def geocoder(app: FastAPI) -> FakeGeocoder:
    """The outside geocoder every request uses; finds nothing until a test fills it."""
    fake = FakeGeocoder()
    app.dependency_overrides[get_geocoder] = lambda: fake
    return fake


@pytest.fixture
async def customer(user_factory: UserFactory) -> User:
    return await user_factory()


@pytest.fixture
def headers(customer: User, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(customer)


@pytest.fixture
async def zone(db_session: AsyncSession) -> None:
    await insert_zone(db_session)


@pytest.fixture
def search(
    client: AsyncClient, headers: dict[str, str], geocoder: FakeGeocoder, zone: None
) -> Callable[..., Any]:
    async def run(q: str, **extra_headers: str) -> Response:
        return await client.get(
            SEARCH_URL, params={"q": q, **CENTRE}, headers=headers | extra_headers
        )

    return run


# ---------------------------------------------------------------------------
# Search: landmarks


@pytest.mark.parametrize("q", ["adama univrsity", "Univ", "ASTU", "አዳማ ዩኒቨርስቲ", "yuniversitii"])
async def test_search_finds_a_landmark_despite_typos(
    q: str, search: Callable[..., Any], db_session: AsyncSession
) -> None:
    await insert_landmark(
        db_session,
        "Adama Science and Technology University",
        name_am="አዳማ ሳይንስና ቴክኖሎጂ ዩኒቨርሲቲ",
        name_om="Yuunivarsiitii Adaamaa",
        aliases=["Adama University", "ASTU", "አዳማ ዩኒቨርሲቲ"],
    )
    await insert_landmark(
        db_session, "Adama Bus Station", category=LandmarkCategory.BUS_STATION, latitude=8.542
    )

    response = await search(q)

    assert names(response) == ["Adama Science and Technology University"]
    assert response.json() == {
        "items": [
            {
                "name": "Adama Science and Technology University",
                "area": "Adama",
                "lat": pytest.approx(8.5634),
                "lng": pytest.approx(39.2898),
                "source": "landmark",
                "category": "university",
                "in_zone": True,
            }
        ],
        "attribution": None,
    }


async def test_names_follow_the_language(
    search: Callable[..., Any], customer: User, db_session: AsyncSession
) -> None:
    await insert_landmark(db_session, name_am="አዳማ ዩኒቨርሲቲ")

    assert names(await search("university")) == ["Adama University"]
    assert names(await search("university", **{"Accept-Language": "am-ET"})) == ["አዳማ ዩኒቨርሲቲ"]
    # No Afaan Oromo name yet.
    assert names(await search("university", **{"Accept-Language": "om"})) == ["Adama University"]
    customer.preferred_language = Language.AM
    await db_session.flush()
    assert names(await search("university")) == ["አዳማ ዩኒቨርሲቲ"]


async def test_best_match_then_nearest_first_and_at_most_eight(
    search: Callable[..., Any], db_session: AsyncSession
) -> None:
    for n in range(9):
        await insert_landmark(
            db_session, f"Hotel {n}", latitude=8.55 - n / 1000, longitude=39.27
        )  # n=9 would be on the centre, so the nearest is 8

    found = names(await search("hotel"))

    assert len(found) == 8
    assert found[0] == "Hotel 8"
    assert "Hotel 0" not in found


async def test_inactive_landmarks_are_not_found(
    search: Callable[..., Any], client: AsyncClient, db_session: AsyncSession
) -> None:
    await insert_landmark(db_session, is_active=False)

    assert names(await search("university")) == []
    pin = await client.get(REVERSE_URL, params={"lat": 8.5634, "lng": 39.2898})
    assert pin.json()["source"] == "area"


async def test_wildcards_are_plain_text(
    search: Callable[..., Any], db_session: AsyncSession
) -> None:
    await insert_landmark(db_session)

    assert names(await search("%%")) == []


# ---------------------------------------------------------------------------
# Search: the user's own places


async def test_own_places_come_after_landmarks_and_before_the_geocoder(
    search: Callable[..., Any],
    geocoder: FakeGeocoder,
    customer: User,
    db_session: AsyncSession,
) -> None:
    parties = await insert_parties(db_session)
    await insert_order(db_session, customer, parties.merchant)
    # The same place again: one result.
    await insert_order(db_session, customer, parties.merchant)
    db_session.add(
        Address(
            user_id=customer.id,
            label=AddressLabel.HOME,
            location=point(8.541, 39.272),
            address_text="Bole kebele 04",
            landmark="Blue gate",
        )
    )
    await insert_landmark(db_session, "Bole Hotel", category=LandmarkCategory.HOTEL)
    geocoder.places = [
        GeocodedPlace("Bole Cafe", "Bole", 8.531, 39.261),
        # Our landmark again, a few metres off.
        GeocodedPlace("Bole hotel", None, 8.56345, 39.28981),
    ]

    response = await search("bole")

    assert [(i["name"], i["source"], i["area"]) for i in response.json()["items"]] == [
        ("Bole Hotel", "landmark", "Adama"),
        ("Bole kebele 04", "saved_address", "Blue gate"),
        ("Bole road, house 12", "recent", "Next to the blue kiosk"),
        ("Bole Cafe", "geocoder", "Bole"),
    ]
    assert response.json()["attribution"] == "Fake maps"


async def test_recent_parcel_dropoffs_are_found(
    search: Callable[..., Any], customer: User, db_session: AsyncSession
) -> None:
    parcel = await insert_priced_parcel(db_session, customer, 10_000, 7_000, settings_version=1)

    response = await search(parcel.dropoff_address_text)

    assert [i["source"] for i in response.json()["items"]] == ["recent"]
    assert names(response) == [parcel.dropoff_address_text]


async def test_other_users_places_are_never_returned(
    search: Callable[..., Any], db_session: AsyncSession
) -> None:
    parties = await insert_parties(db_session)
    await insert_order(db_session, parties.customer, parties.merchant)
    await insert_priced_parcel(db_session, parties.customer, 10_000, 7_000, settings_version=1)
    db_session.add(
        Address(
            user_id=parties.customer.id,
            label=AddressLabel.HOME,
            location=point(8.541, 39.272),
            address_text="Bole kebele 04",
        )
    )
    await db_session.flush()

    assert names(await search("bole")) == []


# ---------------------------------------------------------------------------
# Search: zones


async def test_places_outside_the_zone_are_flagged_and_last(
    search: Callable[..., Any], geocoder: FakeGeocoder, db_session: AsyncSession
) -> None:
    await insert_landmark(db_session, "Hotel Addis", latitude=9.03, longitude=38.74)
    geocoder.places = [
        GeocodedPlace("Hotel Geda", None, 8.70, 39.27),
        GeocodedPlace("Hotel Ras", None, 8.54, 39.26),
    ]

    response = await search("hotel")

    assert [(i["name"], i["in_zone"], i["area"]) for i in response.json()["items"]] == [
        ("Hotel Ras", True, None),
        ("Hotel Addis", False, None),
        ("Hotel Geda", False, None),
    ]


async def test_without_an_active_zone_the_geocoder_is_not_asked(
    client: AsyncClient, headers: dict[str, str], geocoder: FakeGeocoder, db_session: AsyncSession
) -> None:
    await insert_zone(db_session, is_active=False)
    await insert_landmark(db_session)

    response = await client.get(SEARCH_URL, params={"q": "university", **CENTRE}, headers=headers)

    assert [i["in_zone"] for i in response.json()["items"]] == [False]
    assert geocoder.queries == []


# ---------------------------------------------------------------------------
# Search: the geocoder


async def test_geocoder_failure_returns_the_rest(
    search: Callable[..., Any], geocoder: FakeGeocoder, db_session: AsyncSession, redis: Redis
) -> None:
    await insert_landmark(db_session)
    geocoder.error = GeocoderError("TimeoutError")

    response = await search("university")

    assert names(response) == ["Adama University"]
    assert response.json()["attribution"] is None
    # A failure is not remembered: the next search asks again.
    assert await redis.keys("geo:search:*") == []
    geocoder.error = None
    geocoder.places = [GeocodedPlace("University Road", None, 8.531, 39.261)]
    assert names(await search("university")) == ["Adama University", "University Road"]


async def test_geocoder_answers_are_cached_for_a_day(
    search: Callable[..., Any], geocoder: FakeGeocoder, redis: Redis
) -> None:
    geocoder.places = [GeocodedPlace("Bole Cafe", "Bole", 8.531, 39.261)]

    first = await search("Bole  Cafe")
    second = await search("bole cafe")

    assert first.json() == second.json()
    assert len(geocoder.queries) == 1
    [key] = await redis.keys("geo:search:*")
    assert 86_000 < await redis.ttl(key) <= 86_400
    # The provider learns the text and the rounded point only.
    query = geocoder.queries[0]
    assert (query.text, query.latitude, query.longitude) == ("Bole Cafe", 8.54, 39.27)


async def test_answers_that_may_not_be_stored_are_not_cached(
    search: Callable[..., Any], geocoder: FakeGeocoder, redis: Redis
) -> None:
    geocoder.cacheable = False
    geocoder.places = [GeocodedPlace("Bole Cafe", "Bole", 8.531, 39.261)]

    await search("bole cafe")
    await search("bole cafe")

    assert len(geocoder.queries) == 2
    assert await redis.keys("geo:search:*") == []


async def test_a_full_list_does_not_ask_the_geocoder(
    search: Callable[..., Any], geocoder: FakeGeocoder, db_session: AsyncSession
) -> None:
    for n in range(8):
        await insert_landmark(db_session, f"Hotel {n}", latitude=8.53 + n / 1000)

    assert len(names(await search("hotel"))) == 8
    assert geocoder.queries == []


# ---------------------------------------------------------------------------
# Search: access


async def test_search_requires_sign_in(client: AsyncClient) -> None:
    response = await client.get(SEARCH_URL, params={"q": "hotel", **CENTRE})

    assert response.status_code == 401


@pytest.mark.parametrize(
    "params",
    [
        {"q": "a", **CENTRE},
        {"q": " a ", **CENTRE},
        {"q": "x" * 101, **CENTRE},
        CENTRE,
        {"q": "hotel"},
        {"q": "hotel", "lat": 91, "lng": 39},
    ],
)
async def test_search_validates_its_input(
    params: dict[str, Any], client: AsyncClient, headers: dict[str, str]
) -> None:
    response = await client.get(SEARCH_URL, params=params, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_search_is_limited_to_30_a_minute_per_user(
    search: Callable[..., Any],
    client: AsyncClient,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
) -> None:
    for _ in range(30):
        assert (await search("hotel")).status_code == 200

    refused = await search("hotel")
    other = await client.get(
        SEARCH_URL, params={"q": "hotel", **CENTRE}, headers=auth_headers(await user_factory())
    )

    assert refused.status_code == 429
    assert refused.json()["error"]["details"]["retry_after"] <= 60
    assert other.status_code == 200


# ---------------------------------------------------------------------------
# Reverse


async def test_reverse_names_a_pin_after_the_nearest_landmark(
    client: AsyncClient, db_session: AsyncSession, zone: None
) -> None:
    await insert_landmark(db_session, name_am="አዳማ ዩኒቨርሲቲ")
    await insert_landmark(db_session, "Far Hotel", latitude=8.5660)
    pin = {"lat": 8.5630, "lng": 39.2890}

    english = await client.get(REVERSE_URL, params=pin)
    amharic = await client.get(REVERSE_URL, params=pin, headers={"Accept-Language": "am"})

    assert english.status_code == 200
    body = english.json()
    assert (body["name"], body["source"]) == ("Adama University", "landmark")
    assert 80 <= body["distance_m"] <= 120
    assert amharic.json()["name"] == "አዳማ ዩኒቨርሲቲ"


async def test_reverse_falls_back_to_the_zone_then_to_nothing(
    client: AsyncClient, db_session: AsyncSession, zone: None
) -> None:
    await insert_landmark(db_session)

    in_zone = await client.get(REVERSE_URL, params={"lat": 8.50, "lng": 39.22})
    nowhere = await client.get(REVERSE_URL, params={"lat": 9.03, "lng": 38.74})

    assert in_zone.json() == {"name": "Adama", "source": "area", "distance_m": None}
    assert nowhere.json() == {"name": None, "source": None, "distance_m": None}


async def test_reverse_validates_its_input(client: AsyncClient) -> None:
    response = await client.get(REVERSE_URL, params={"lat": 200, "lng": 39})

    assert response.status_code == 422


# ---------------------------------------------------------------------------
# Admin


@pytest.fixture
def admin_headers(admin: User, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(admin)


@pytest.fixture
async def admin(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.ADMIN)


def body(**overrides: Any) -> dict[str, Any]:
    return {
        "name_en": "Adama Ras Hotel",
        "category": "hotel",
        "latitude": 8.539,
        "longitude": 39.261,
    } | overrides


async def test_create_landmark_is_audited(
    client: AsyncClient, admin: User, admin_headers: dict[str, str], db_session: AsyncSession
) -> None:
    response = await client.post(
        ADMIN_URL,
        json=body(name_am=" አዳማ ራስ ሆቴል ", aliases=["Ras", "ras", "Ras Hotel"]),
        headers=admin_headers,
    )

    assert response.status_code == 201, response.text
    created = response.json()
    assert created["name_am"] == "አዳማ ራስ ሆቴል"
    assert created["name_om"] is None
    assert created["aliases"] == ["Ras", "Ras Hotel"]
    assert (created["is_active"], created["needs_verification"]) == (True, False)
    row = await db_session.scalar(select(AuditLog).where(AuditLog.action == "landmark.create"))
    assert row is not None and row.actor_user_id == admin.id
    fetched = await client.get(f"{ADMIN_URL}/{created['id']}", headers=admin_headers)
    assert fetched.json() == created


async def test_update_landmark_changes_search_at_once(
    client: AsyncClient,
    admin_headers: dict[str, str],
    search: Callable[..., Any],
    db_session: AsyncSession,
) -> None:
    landmark = await insert_landmark(db_session, name_om="Yuunivarsiitii", needs_verification=True)
    url = f"{ADMIN_URL}/{landmark.id}"
    assert names(await search("astu")) == []

    updated = await client.patch(
        url,
        json={
            "aliases": ["ASTU"],
            "name_om": None,
            "needs_verification": False,
            "latitude": 8.55,
            "longitude": 39.28,
        },
        headers=admin_headers,
    )

    assert updated.status_code == 200, updated.text
    assert updated.json()["name_en"] == "Adama University"
    assert updated.json()["name_om"] is None
    assert updated.json()["needs_verification"] is False
    [place] = (await search("astu")).json()["items"]
    assert (place["lat"], place["lng"]) == (pytest.approx(8.55), pytest.approx(39.28))
    row = await db_session.scalar(select(AuditLog).where(AuditLog.action == "landmark.update"))
    assert row is not None

    deactivated = await client.patch(url, json={"is_active": False}, headers=admin_headers)

    assert deactivated.json()["is_active"] is False
    assert names(await search("astu")) == []


async def test_list_landmarks_filters(
    client: AsyncClient, admin_headers: dict[str, str], db_session: AsyncSession
) -> None:
    await insert_landmark(db_session, "B University", needs_verification=True)
    await insert_landmark(db_session, "A Hotel", category=LandmarkCategory.HOTEL, is_active=False)

    async def listed(**params: Any) -> list[str]:
        response = await client.get(ADMIN_URL, params=params, headers=admin_headers)
        assert response.status_code == 200, response.text
        return [item["name_en"] for item in response.json()["items"]]

    assert await listed() == ["A Hotel", "B University"]
    assert await listed(q="univrsity") == ["B University"]
    assert await listed(category="hotel") == ["A Hotel"]
    assert await listed(is_active=True) == ["B University"]
    assert await listed(needs_verification=True) == ["B University"]
    assert await listed(page_size=1) == ["A Hotel"]


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"name_en": " "}, "VALIDATION_FAILED"),
        ({"category": "castle"}, "VALIDATION_FAILED"),
        ({"aliases": ["x"] * 21}, "VALIDATION_FAILED"),
        ({"unknown": 1}, "VALIDATION_FAILED"),
        ({"latitude": 51.5, "longitude": 0}, "OUT_OF_RANGE"),
    ],
)
async def test_create_landmark_validates(
    changes: dict[str, Any], code: str, client: AsyncClient, admin_headers: dict[str, str]
) -> None:
    response = await client.post(ADMIN_URL, json=body(**changes), headers=admin_headers)

    assert response.status_code == 422
    assert error_code(response) == code


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"name_en": None}, "VALIDATION_FAILED"),
        ({"latitude": 8.5}, "VALIDATION_FAILED"),
        ({"latitude": 51.5, "longitude": 0}, "OUT_OF_RANGE"),
    ],
)
async def test_update_landmark_validates(
    changes: dict[str, Any],
    code: str,
    client: AsyncClient,
    admin_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    landmark = await insert_landmark(db_session)

    response = await client.patch(f"{ADMIN_URL}/{landmark.id}", json=changes, headers=admin_headers)

    assert response.status_code == 422
    assert error_code(response) == code


async def test_landmark_not_found(client: AsyncClient, admin_headers: dict[str, str]) -> None:
    url = f"{ADMIN_URL}/{uuid.uuid4()}"

    for response in (
        await client.get(url, headers=admin_headers),
        await client.patch(url, json={"is_active": False}, headers=admin_headers),
    ):
        assert response.status_code == 404
        assert error_code(response) == "LANDMARK_NOT_FOUND"


async def test_only_admins_manage_landmarks(client: AsyncClient, headers: dict[str, str]) -> None:
    url = f"{ADMIN_URL}/{uuid.uuid4()}"
    requests: list[tuple[str, str, dict[str, Any] | None]] = [
        ("GET", ADMIN_URL, None),
        ("GET", url, None),
        ("POST", ADMIN_URL, body()),
        ("PATCH", url, {"is_active": False}),
    ]

    for method, target, json in requests:
        anonymous = await client.request(method, target, json=json)
        customer = await client.request(method, target, json=json, headers=headers)
        assert anonymous.status_code == 401, (method, target)
        assert customer.status_code == 403, (method, target)
