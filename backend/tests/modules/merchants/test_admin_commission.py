"""PUT /admin/merchants/{id}/commission: a merchant's own commission rate."""

import uuid
from collections.abc import Callable

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.merchants.models import Merchant, MerchantStatus
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.admins.helpers import make_admin
from tests.modules.merchants.helpers import admin_url, error_code, insert_merchant

AuthHeaders = Callable[[User], dict[str, str]]


@pytest.fixture
async def merchant(db_session: AsyncSession, user_factory: UserFactory) -> Merchant:
    owner = await user_factory(role=UserRole.MERCHANT_OWNER)
    return await insert_merchant(db_session, owner, status=MerchantStatus.APPROVED)


@pytest.fixture
async def headers(user_factory: UserFactory, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(await user_factory(role=UserRole.ADMIN))  # super_admin


def url(merchant_id: object) -> str:
    return admin_url(merchant_id, "commission")


async def test_set_and_clear_the_rate_with_audit(
    client: AsyncClient, db_session: AsyncSession, merchant: Merchant, headers: dict[str, str]
) -> None:
    set_ = await client.put(url(merchant.id), json={"commission_rate_bps": 1250}, headers=headers)
    cleared = await client.put(
        url(merchant.id), json={"commission_rate_bps": None}, headers=headers
    )

    assert set_.status_code == 200
    assert set_.json()["commission_rate_bps"] == 1250
    assert cleared.status_code == 200
    assert cleared.json()["commission_rate_bps"] is None
    rows = list(
        await db_session.scalars(
            select(AuditLog)
            .where(AuditLog.entity_id == merchant.id, AuditLog.action == "merchant.set_commission")
            .order_by(AuditLog.created_at, AuditLog.id)
        )
    )
    assert [(r.before, r.after) for r in rows] == [
        ({"commission_rate_bps": None}, {"commission_rate_bps": 1250}),
        ({"commission_rate_bps": 1250}, {"commission_rate_bps": None}),
    ]


@pytest.mark.parametrize(
    "body", [{"commission_rate_bps": -1}, {"commission_rate_bps": 5001}, {}, {"rate": 10}]
)
async def test_validation(
    client: AsyncClient, merchant: Merchant, headers: dict[str, str], body: dict[str, object]
) -> None:
    response = await client.put(url(merchant.id), json=body, headers=headers)

    assert response.status_code == 422


async def test_unknown_merchant_is_404(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.put(url(uuid.uuid4()), json={"commission_rate_bps": 0}, headers=headers)

    assert response.status_code == 404
    assert error_code(response) == "MERCHANT_NOT_FOUND"


@pytest.mark.parametrize("role", ["operations", "finance", "support"])
async def test_needs_settings_edit(
    client: AsyncClient,
    db_session: AsyncSession,
    merchant: Merchant,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
    role: str,
) -> None:
    admin = await make_admin(user_factory, db_session, role)

    response = await client.put(
        url(merchant.id), json={"commission_rate_bps": 0}, headers=auth_headers(admin)
    )

    assert response.status_code == 403
    assert error_code(response) == "PERMISSION_DENIED"


async def test_unauthorised_and_wrong_role(
    client: AsyncClient, merchant: Merchant, user_factory: UserFactory, auth_headers: AuthHeaders
) -> None:
    owner = await user_factory(role=UserRole.MERCHANT_OWNER)

    anonymous = await client.put(url(merchant.id), json={"commission_rate_bps": 0})
    as_owner = await client.put(
        url(merchant.id), json={"commission_rate_bps": 0}, headers=auth_headers(owner)
    )

    assert anonymous.status_code == 401
    assert as_owner.status_code == 403
