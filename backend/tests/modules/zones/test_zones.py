"""Admin CRUD of delivery zones (GeoJSON) and the public GET /zones/check."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.users.models import User, UserRole
from app.modules.zones import repository
from app.modules.zones.models import DeliveryZone
from tests.factories import UserFactory

ADMIN_URL = "/api/v1/admin/zones"
CHECK_URL = "/api/v1/zones/check"

AuthHeaders = Callable[[User], dict[str, str]]

# Around central Adama, [longitude, latitude].
ADAMA = [[39.20, 8.48], [39.34, 8.48], [39.34, 8.60], [39.20, 8.60], [39.20, 8.48]]
ADAMA_HOLE = [[39.26, 8.53], [39.28, 8.53], [39.28, 8.55], [39.26, 8.55], [39.26, 8.53]]
INSIDE_ADAMA = {"lat": 8.5400, "lng": 39.2700}
IN_THE_HOLE = {"lat": 8.5400, "lng": 39.2700}
ADDIS_ABABA = {"lat": 9.0300, "lng": 38.7400}


def polygon(*rings: list[list[float]]) -> dict[str, Any]:
    return {"type": "Polygon", "coordinates": list(rings) or [ADAMA]}


def zone_body(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {"name": "Adama", "polygon": polygon()}
    body.update(overrides)
    return body


def error_code(response: Response) -> str:
    code: str = response.json()["error"]["code"]
    return code


@pytest.fixture
async def admin(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.ADMIN)


@pytest.fixture
def headers(admin: User, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(admin)


async def insert_zone(
    session: AsyncSession,
    name: str = "Adama",
    rings: list[list[list[float]]] | None = None,
    *,
    is_active: bool = True,
) -> DeliveryZone:
    wkt = repository.polygon_wkt([[(p[0], p[1]) for p in ring] for ring in rings or [ADAMA]])
    zone = DeliveryZone(name=name, polygon=repository.polygon_element(wkt), is_active=is_active)
    return await repository.add(session, zone)


# ---------------------------------------------------------------------------
# Create


async def test_create_zone_is_audited(
    client: AsyncClient, headers: dict[str, str], admin: User, db_session: AsyncSession
) -> None:
    response = await client.post(ADMIN_URL, json=zone_body(), headers=headers)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["name"] == "Adama"
    assert body["is_active"] is True
    assert body["polygon"] == polygon()
    audit = await db_session.scalar(
        select(AuditLog).where(AuditLog.entity_id == uuid.UUID(body["id"]))
    )
    assert audit is not None
    assert audit.action == "delivery_zone.create"
    assert audit.actor_user_id == admin.id
    assert audit.before is None
    assert audit.after == {"name": "Adama", "is_active": True, "polygon": polygon()}


async def test_create_zone_with_a_hole(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.post(
        ADMIN_URL, json=zone_body(polygon=polygon(ADAMA, ADAMA_HOLE)), headers=headers
    )

    assert response.status_code == 201, response.text
    assert len(response.json()["polygon"]["coordinates"]) == 2


async def test_create_inactive_zone(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.post(ADMIN_URL, json=zone_body(is_active=False), headers=headers)

    assert response.status_code == 201
    assert response.json()["is_active"] is False


@pytest.mark.parametrize(
    "polygon_json",
    [
        {"type": "Point", "coordinates": [39.27, 8.54]},
        {"type": "Polygon", "coordinates": []},
        {"type": "Polygon", "coordinates": [ADAMA[:3]]},  # fewer than 4 positions
        {"type": "Polygon", "coordinates": [ADAMA[:-1]]},  # not closed
        {"type": "Polygon", "coordinates": [[[*p, 2400.0] for p in ADAMA]]},  # altitude
        {"type": "Polygon", "coordinates": [[[39.2], *ADAMA[1:]]]},
        {"type": "Polygon", "coordinates": [ADAMA], "crs": "EPSG:4326"},
        {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ADAMA]}},
    ],
)
async def test_create_zone_rejects_malformed_geojson(
    client: AsyncClient, headers: dict[str, str], polygon_json: dict[str, Any]
) -> None:
    response = await client.post(ADMIN_URL, json=zone_body(polygon=polygon_json), headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


@pytest.mark.parametrize("overrides", [{"name": ""}, {"name": "x" * 101}, {"polygon": None}])
async def test_create_zone_validation_errors(
    client: AsyncClient, headers: dict[str, str], overrides: dict[str, Any]
) -> None:
    response = await client.post(ADMIN_URL, json=zone_body(**overrides), headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


@pytest.mark.parametrize(
    "ring",
    [
        # Nairobi, Kenya.
        [[36.70, -1.35], [36.95, -1.35], [36.95, -1.20], [36.70, -1.20], [36.70, -1.35]],
        # Adama with latitude and longitude swapped.
        [[p[1], p[0]] for p in ADAMA],
        # One vertex just across the border box.
        [[39.20, 8.48], [48.01, 8.48], [39.34, 8.60], [39.20, 8.48]],
    ],
)
async def test_create_zone_outside_ethiopia(
    client: AsyncClient, headers: dict[str, str], ring: list[list[float]]
) -> None:
    response = await client.post(ADMIN_URL, json=zone_body(polygon=polygon(ring)), headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "ZONE_OUTSIDE_ETHIOPIA"
    assert response.json()["error"]["details"]["longitude_range"] == [33.0, 48.0]


async def test_create_zone_rejects_self_intersecting_polygon(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    bowtie = [[39.20, 8.48], [39.34, 8.60], [39.34, 8.48], [39.20, 8.60], [39.20, 8.48]]

    response = await client.post(
        ADMIN_URL, json=zone_body(polygon=polygon(bowtie)), headers=headers
    )

    assert response.status_code == 422
    assert error_code(response) == "INVALID_POLYGON"
    assert "Self-intersection" in response.json()["error"]["details"]["reason"]


async def test_create_zone_rejects_hole_outside_the_shell(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    far_hole = [[39.40, 8.70], [39.42, 8.70], [39.42, 8.72], [39.40, 8.72], [39.40, 8.70]]

    response = await client.post(
        ADMIN_URL, json=zone_body(polygon=polygon(ADAMA, far_hole)), headers=headers
    )

    assert response.status_code == 422
    assert error_code(response) == "INVALID_POLYGON"


async def test_create_zone_name_taken(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    await insert_zone(db_session, "Adama")

    response = await client.post(ADMIN_URL, json=zone_body(), headers=headers)

    assert response.status_code == 409
    assert error_code(response) == "ZONE_NAME_TAKEN"


# ---------------------------------------------------------------------------
# Read


async def test_list_and_get_zones(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    adama = await insert_zone(db_session, "Adama")
    await insert_zone(db_session, "Wenji", is_active=False)

    listing = await client.get(ADMIN_URL, headers=headers)
    one = await client.get(f"{ADMIN_URL}/{adama.id}", headers=headers)

    assert listing.status_code == 200
    assert [(z["name"], z["is_active"]) for z in listing.json()["items"]] == [
        ("Adama", True),
        ("Wenji", False),
    ]
    assert listing.json()["has_next"] is False
    assert one.status_code == 200
    assert one.json()["polygon"] == polygon()


async def test_get_unknown_zone(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.get(f"{ADMIN_URL}/{uuid.uuid4()}", headers=headers)

    assert response.status_code == 404
    assert error_code(response) == "ZONE_NOT_FOUND"


# ---------------------------------------------------------------------------
# Update


async def test_update_zone_is_audited(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    zone = await insert_zone(db_session)

    response = await client.patch(
        f"{ADMIN_URL}/{zone.id}",
        json={"is_active": False, "polygon": polygon(ADAMA, ADAMA_HOLE)},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["name"] == "Adama"
    assert body["is_active"] is False
    assert body["polygon"] == polygon(ADAMA, ADAMA_HOLE)
    audit = await db_session.scalar(
        select(AuditLog).where(
            AuditLog.entity_id == zone.id, AuditLog.action == "delivery_zone.update"
        )
    )
    assert audit is not None and audit.before is not None and audit.after is not None
    assert audit.before["is_active"] is True and audit.after["is_active"] is False
    assert audit.before["polygon"] == polygon()
    assert audit.after["polygon"] == polygon(ADAMA, ADAMA_HOLE)


async def test_update_zone_rename(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    zone = await insert_zone(db_session)

    response = await client.patch(
        f"{ADMIN_URL}/{zone.id}", json={"name": "Adama centre"}, headers=headers
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Adama centre"


async def test_update_zone_name_taken(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    await insert_zone(db_session, "Adama")
    wenji = await insert_zone(db_session, "Wenji")

    response = await client.patch(
        f"{ADMIN_URL}/{wenji.id}", json={"name": "Adama"}, headers=headers
    )

    assert response.status_code == 409
    assert error_code(response) == "ZONE_NAME_TAKEN"


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"name": None}, "VALIDATION_FAILED"),
        ({"is_active": None}, "VALIDATION_FAILED"),
        ({"color": "red"}, "VALIDATION_FAILED"),
        ({"polygon": polygon([[p[1], p[0]] for p in ADAMA])}, "ZONE_OUTSIDE_ETHIOPIA"),
    ],
)
async def test_update_zone_validation_errors(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    body: dict[str, Any],
    code: str,
) -> None:
    zone = await insert_zone(db_session)

    response = await client.patch(f"{ADMIN_URL}/{zone.id}", json=body, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == code


async def test_update_unknown_zone(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.patch(
        f"{ADMIN_URL}/{uuid.uuid4()}", json={"is_active": False}, headers=headers
    )

    assert response.status_code == 404
    assert error_code(response) == "ZONE_NOT_FOUND"


# ---------------------------------------------------------------------------
# Delete


async def test_delete_zone_is_audited(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    zone = await insert_zone(db_session)

    response = await client.delete(f"{ADMIN_URL}/{zone.id}", headers=headers)

    assert response.status_code == 204
    assert await db_session.get(DeliveryZone, zone.id, populate_existing=True) is None
    audit = await db_session.scalar(
        select(AuditLog).where(
            AuditLog.entity_id == zone.id, AuditLog.action == "delivery_zone.delete"
        )
    )
    assert audit is not None and audit.after is None
    assert audit.before is not None and audit.before["name"] == "Adama"


async def test_delete_unknown_zone(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.delete(f"{ADMIN_URL}/{uuid.uuid4()}", headers=headers)

    assert response.status_code == 404
    assert error_code(response) == "ZONE_NOT_FOUND"


# ---------------------------------------------------------------------------
# Admin access


ADMIN_CALLS: list[tuple[str, str, dict[str, Any] | None]] = [
    ("GET", ADMIN_URL, None),
    ("POST", ADMIN_URL, zone_body()),
    ("GET", f"{ADMIN_URL}/{uuid.uuid4()}", None),
    ("PATCH", f"{ADMIN_URL}/{uuid.uuid4()}", {"is_active": False}),
    ("DELETE", f"{ADMIN_URL}/{uuid.uuid4()}", None),
]


@pytest.mark.parametrize(("method", "url", "body"), ADMIN_CALLS)
async def test_admin_endpoints_require_authentication(
    client: AsyncClient, method: str, url: str, body: dict[str, Any] | None
) -> None:
    response = await client.request(method, url, json=body)

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


@pytest.mark.parametrize(("method", "url", "body"), ADMIN_CALLS)
async def test_admin_endpoints_are_admin_only(
    client: AsyncClient,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
    method: str,
    url: str,
    body: dict[str, Any] | None,
) -> None:
    customer = await user_factory(role=UserRole.CUSTOMER)

    response = await client.request(method, url, json=body, headers=auth_headers(customer))

    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"


# ---------------------------------------------------------------------------
# Public check


async def test_check_inside_an_active_zone(client: AsyncClient, db_session: AsyncSession) -> None:
    await insert_zone(db_session)

    response = await client.get(CHECK_URL, params=INSIDE_ADAMA)

    assert response.status_code == 200
    assert response.json() == {"inside": True}


async def test_check_outside_every_zone(client: AsyncClient, db_session: AsyncSession) -> None:
    await insert_zone(db_session)

    response = await client.get(CHECK_URL, params=ADDIS_ABABA)

    assert response.json() == {"inside": False}


async def test_check_ignores_inactive_zones(client: AsyncClient, db_session: AsyncSession) -> None:
    await insert_zone(db_session, is_active=False)

    response = await client.get(CHECK_URL, params=INSIDE_ADAMA)

    assert response.json() == {"inside": False}


async def test_check_without_zones(client: AsyncClient) -> None:
    response = await client.get(CHECK_URL, params=INSIDE_ADAMA)

    assert response.json() == {"inside": False}


async def test_check_inside_a_hole(client: AsyncClient, db_session: AsyncSession) -> None:
    await insert_zone(db_session, rings=[ADAMA, ADAMA_HOLE])

    response = await client.get(CHECK_URL, params=IN_THE_HOLE)

    assert response.json() == {"inside": False}


async def test_check_on_the_edge_counts_as_inside(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await insert_zone(db_session)

    response = await client.get(CHECK_URL, params={"lat": 8.48, "lng": 39.20})

    assert response.json() == {"inside": True}


@pytest.mark.parametrize(
    "params",
    [{"lat": 91, "lng": 39.27}, {"lat": 8.54, "lng": -181}, {"lat": 8.54}, {"lat": "x", "lng": 1}],
)
async def test_check_validation_errors(client: AsyncClient, params: dict[str, Any]) -> None:
    response = await client.get(CHECK_URL, params=params)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"
