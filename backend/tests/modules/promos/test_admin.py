"""Admin CRUD of promo codes: /admin/promo-codes."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.orders.models import CheckoutGroup, CheckoutGroupStatus, PaymentMethod
from app.modules.promos.models import PromoCode
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory

URL = "/api/v1/admin/promo-codes"

AuthHeaders = Callable[[User], dict[str, str]]


def code_url(promo_id: object) -> str:
    return f"{URL}/{promo_id}"


def error_code(response: Response) -> str:
    code: str = response.json()["error"]["code"]
    return code


def body(**overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "code": "welcome10",
        "discount_type": "percent",
        "discount_value": 1_000,
        "max_discount_santim": 5_000,
        "min_subtotal_santim": 10_000,
        "valid_from": "2026-12-01T00:00:00Z",
        "valid_to": "2027-01-01T00:00:00+03:00",
        "usage_limit": 100,
        "per_user_limit": 1,
    }
    values.update(overrides)
    return values


@pytest.fixture
async def admin(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.ADMIN)


@pytest.fixture
def headers(admin: User, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(admin)


async def create(client: AsyncClient, headers: dict[str, str], **overrides: Any) -> dict[str, Any]:
    response = await client.post(URL, json=body(**overrides), headers=headers)
    assert response.status_code == 201, response.text
    created: dict[str, Any] = response.json()
    return created


async def audits(session: AsyncSession, promo_id: str) -> list[AuditLog]:
    result = await session.scalars(
        select(AuditLog)
        .where(AuditLog.entity_id == uuid.UUID(promo_id))
        .order_by(AuditLog.created_at, AuditLog.id)
    )
    return list(result)


# ---------------------------------------------------------------------------
# Authentication and roles

ENDPOINTS = [
    ("GET", URL, None),
    ("POST", URL, body()),
    ("GET", code_url(uuid.uuid4()), None),
    ("PATCH", code_url(uuid.uuid4()), {"is_active": False}),
    ("DELETE", code_url(uuid.uuid4()), None),
]


@pytest.mark.parametrize(("method", "url", "json"), ENDPOINTS)
async def test_requires_authentication(
    client: AsyncClient, method: str, url: str, json: dict[str, Any] | None
) -> None:
    response = await client.request(method, url, json=json)
    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


@pytest.mark.parametrize(("method", "url", "json"), ENDPOINTS)
async def test_admins_only(
    client: AsyncClient,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
    method: str,
    url: str,
    json: dict[str, Any] | None,
) -> None:
    customer = await user_factory(role=UserRole.CUSTOMER)
    response = await client.request(method, url, json=json, headers=auth_headers(customer))
    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"


# ---------------------------------------------------------------------------
# Create


async def test_create_is_audited(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession, admin: User
) -> None:
    created = await create(client, headers)

    assert created["code"] == "WELCOME10"  # stored upper case
    assert created["discount_type"] == "percent"
    assert created["discount_value"] == 1_000
    assert created["valid_to"] == "2026-12-31T21:00:00Z"  # UTC
    assert created["is_active"] is True
    assert created["used_count"] == 0
    (audit,) = await audits(db_session, created["id"])
    assert audit.action == "promo_code.create"
    assert audit.actor_user_id == admin.id
    assert audit.before is None
    assert audit.after is not None
    assert audit.after["code"] == "WELCOME10"


async def test_create_minimal_fixed_code(client: AsyncClient, headers: dict[str, str]) -> None:
    created = await create(
        client,
        headers,
        code="TAKE50",
        discount_type="fixed",
        discount_value=5_000,
        max_discount_santim=None,
        min_subtotal_santim=0,
        valid_to=None,
        usage_limit=None,
        per_user_limit=None,
    )
    assert created["discount_type"] == "fixed"
    assert created["valid_to"] is None
    assert created["usage_limit"] is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"code": "ab"},  # too short
        {"code": "HAS SPACE"},
        {"code": "x" * 33},
        {"discount_type": "bogo"},
        {"discount_value": 0},
        {"discount_value": 10_001},  # more than 100 %
        {"max_discount_santim": 0},
        {"min_subtotal_santim": -1},
        {"valid_from": "2026-12-01T00:00:00"},  # no time zone
        {"valid_to": "2026-11-30T00:00:00Z"},  # before valid_from
        {"usage_limit": 0},
        {"per_user_limit": 0},
        {"unknown": 1},
    ],
)
async def test_create_validation_errors(
    client: AsyncClient, headers: dict[str, str], overrides: dict[str, Any]
) -> None:
    response = await client.post(URL, json=body(**overrides), headers=headers)
    assert response.status_code == 422, response.text
    assert error_code(response) == "VALIDATION_FAILED"


async def test_code_taken_ignoring_case(client: AsyncClient, headers: dict[str, str]) -> None:
    await create(client, headers, code="SAVE")
    response = await client.post(URL, json=body(code="save"), headers=headers)
    assert response.status_code == 409
    assert error_code(response) == "PROMO_CODE_TAKEN"


# ---------------------------------------------------------------------------
# Read


async def test_list_and_get(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    user_factory: UserFactory,
) -> None:
    older = await create(client, headers, code="OLDER")
    newer = await create(client, headers, code="NEWER")
    customer = await user_factory(role=UserRole.CUSTOMER)
    for status in (CheckoutGroupStatus.PENDING_PAYMENT, CheckoutGroupStatus.CANCELLED):
        db_session.add(
            CheckoutGroup(
                customer_id=customer.id,
                status=status,
                payment_method=PaymentMethod.CHAPA,
                total_santim=1_000,
                promo_code_id=uuid.UUID(older["id"]),
            )
        )
    await db_session.flush()

    listed = await client.get(URL, headers=headers)

    assert listed.status_code == 200
    items = listed.json()["items"]
    assert [i["code"] for i in items[:2]] == ["NEWER", "OLDER"]
    assert items[1]["used_count"] == 1  # the cancelled checkout does not count
    one = await client.get(code_url(newer["id"]), headers=headers)
    assert one.status_code == 200
    assert one.json() == newer


async def test_get_unknown(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.get(code_url(uuid.uuid4()), headers=headers)
    assert response.status_code == 404
    assert error_code(response) == "PROMO_CODE_NOT_FOUND"


async def test_get_validates_the_id(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.get(code_url("not-a-uuid"), headers=headers)
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# Update


async def test_update_only_sent_fields_and_audit(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    created = await create(client, headers)

    response = await client.patch(
        code_url(created["id"]),
        json={"is_active": False, "usage_limit": None},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    updated = response.json()
    assert updated["is_active"] is False
    assert updated["usage_limit"] is None
    assert updated["discount_value"] == created["discount_value"]
    assert updated["code"] == "WELCOME10"
    _, audit = await audits(db_session, created["id"])
    assert audit.action == "promo_code.update"
    assert audit.before is not None and audit.after is not None
    assert audit.before["is_active"] is True
    assert audit.after["is_active"] is False


async def test_update_checks_the_result_as_a_whole(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    fixed = await create(client, headers, discount_type="fixed", discount_value=50_000)

    # 50,000 as a percent would be 500 %.
    response = await client.patch(
        code_url(fixed["id"]), json={"discount_type": "percent"}, headers=headers
    )

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


@pytest.mark.parametrize(
    "json",
    [
        {},
        {"code": "RENAMED"},  # the code cannot change
        {"discount_type": None},
        {"is_active": None},
        {"valid_from": "2026-12-01T00:00:00"},
    ],
)
async def test_update_validation_errors(
    client: AsyncClient, headers: dict[str, str], json: dict[str, Any]
) -> None:
    created = await create(client, headers)
    response = await client.patch(code_url(created["id"]), json=json, headers=headers)
    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_update_unknown(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.patch(
        code_url(uuid.uuid4()), json={"is_active": False}, headers=headers
    )
    assert response.status_code == 404
    assert error_code(response) == "PROMO_CODE_NOT_FOUND"


# ---------------------------------------------------------------------------
# Delete


async def test_delete_unused_code(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    created = await create(client, headers)

    response = await client.delete(code_url(created["id"]), headers=headers)

    assert response.status_code == 204
    assert await db_session.get(PromoCode, uuid.UUID(created["id"])) is None
    _, audit = await audits(db_session, created["id"])
    assert audit.action == "promo_code.delete"
    assert audit.after is None


async def test_delete_used_code_is_refused(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    user_factory: UserFactory,
) -> None:
    created = await create(client, headers)
    customer = await user_factory(role=UserRole.CUSTOMER)
    db_session.add(
        CheckoutGroup(
            customer_id=customer.id,
            status=CheckoutGroupStatus.CANCELLED,
            payment_method=PaymentMethod.TELEBIRR,
            total_santim=1_000,
            promo_code_id=uuid.UUID(created["id"]),
        )
    )
    await db_session.flush()

    response = await client.delete(code_url(created["id"]), headers=headers)

    assert response.status_code == 409
    assert error_code(response) == "PROMO_CODE_IN_USE"


async def test_delete_unknown(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.delete(code_url(uuid.uuid4()), headers=headers)
    assert response.status_code == 404
    assert error_code(response) == "PROMO_CODE_NOT_FOUND"
