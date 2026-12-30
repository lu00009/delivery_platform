"""PUT /admin/settings/withdrawals: smallest withdrawal, fee, withdrawals per day."""

from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.admins.helpers import make_admin

URL = "/api/v1/admin/settings"
WITHDRAWALS_URL = f"{URL}/withdrawals"
DEFAULTS: dict[str, Any] = {
    "min_withdrawal_santim": 10_000,
    "max_withdrawals_per_day": 3,
    "withdrawal_fee_santim": 0,
}

AuthHeaders = Callable[[User], dict[str, str]]


@pytest.fixture
async def headers(user_factory: UserFactory, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(await user_factory(role=UserRole.ADMIN))


async def test_defaults(client: AsyncClient, headers: dict[str, str]) -> None:
    assert (await client.get(URL, headers=headers)).json()["withdrawals"] == DEFAULTS


async def test_put_creates_an_audited_version_and_keeps_the_rest(
    client: AsyncClient, db_session: AsyncSession, headers: dict[str, str]
) -> None:
    before = (await client.get(URL, headers=headers)).json()
    body = {**DEFAULTS, "min_withdrawal_santim": 20_000, "withdrawal_fee_santim": 500}

    response = await client.put(WITHDRAWALS_URL, json=body, headers=headers)
    again = await client.put(WITHDRAWALS_URL, json=body, headers=headers)

    assert response.status_code == 200, response.text
    after = response.json()
    assert after["withdrawals"] == body
    assert after["version"] == before["version"] + 1 == again.json()["version"]
    assert after["parcels"] == before["parcels"]
    assert after["commission_rate_bps"] == before["commission_rate_bps"]
    audits = await db_session.scalars(
        select(AuditLog).where(AuditLog.entity_type == "platform_settings")
    )
    assert len(list(audits)) == 1


async def test_other_settings_keep_the_withdrawal_rules(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    body = {**DEFAULTS, "max_withdrawals_per_day": 5}
    await client.put(WITHDRAWALS_URL, json=body, headers=headers)
    current = (await client.get(URL, headers=headers)).json()
    parcels = {**current["parcels"], "free_wait_min": 12}

    response = await client.put(f"{URL}/parcels", json=parcels, headers=headers)

    assert response.status_code == 200, response.text
    assert response.json()["withdrawals"] == body


@pytest.mark.parametrize(
    "overrides",
    [
        {"min_withdrawal_santim": 0},
        {"max_withdrawals_per_day": 0},
        {"withdrawal_fee_santim": -1},
        {"withdrawal_fee_santim": 10_000},  # not below the minimum
        {"min_withdrawal_santim": 100.5},
        {"unknown": 1},
    ],
)
async def test_validation(
    client: AsyncClient, headers: dict[str, str], overrides: dict[str, Any]
) -> None:
    response = await client.put(WITHDRAWALS_URL, json={**DEFAULTS, **overrides}, headers=headers)

    assert response.status_code == 422


async def test_who_may_change_them(
    client: AsyncClient,
    db_session: AsyncSession,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
) -> None:
    owner = await user_factory(role=UserRole.MERCHANT_OWNER)
    support = await make_admin(user_factory, db_session, "support")

    anonymous = await client.put(WITHDRAWALS_URL, json=DEFAULTS)
    as_owner = await client.put(WITHDRAWALS_URL, json=DEFAULTS, headers=auth_headers(owner))
    as_support = await client.put(WITHDRAWALS_URL, json=DEFAULTS, headers=auth_headers(support))

    assert (anonymous.status_code, as_owner.status_code, as_support.status_code) == (401, 403, 403)
