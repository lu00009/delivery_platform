"""Courier bonuses: POST/GET /admin/couriers/{id}/bonuses and GET /courier/bonuses."""

import uuid
from collections.abc import Callable

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.ledger import service as ledger
from app.modules.ledger.models import PLATFORM_ACCOUNT, LedgerEntry, LedgerEntryType
from app.modules.payouts.models import CourierBonus
from app.modules.users.models import User
from tests.factories import UserFactory
from tests.modules.admins.helpers import make_admin
from tests.modules.ledger.helpers import ADMIN_PAYOUTS_URL
from tests.modules.orders.helpers import Parties, error_code

Headers = Callable[[User], dict[str, str]]
API = "/api/v1"
MY_BONUSES_URL = f"{API}/courier/bonuses"
BONUS = {"amount_santim": 5_000, "reason": "Top courier of the week"}


def bonuses_url(courier_id: object) -> str:
    return f"{API}/admin/couriers/{courier_id}/bonuses"


def idem(headers: dict[str, str], key: str | None = None) -> dict[str, str]:
    return {**headers, "Idempotency-Key": key or uuid.uuid4().hex}


@pytest.fixture
def admin_headers(parties: Parties, auth_headers: Headers) -> dict[str, str]:
    return auth_headers(parties.admin)


async def test_grant_credits_the_courier_in_full(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    admin_headers: dict[str, str],
) -> None:
    response = await client.post(
        bonuses_url(parties.courier.id), json=BONUS, headers=idem(admin_headers)
    )

    assert response.status_code == 201
    body = response.json()
    assert body["courier_id"] == str(parties.courier.id)
    assert body["amount_santim"] == 5_000
    assert body["reason"] == "Top courier of the week"
    assert body["granted_by_admin_id"] == str(parties.admin.id)
    courier_account = ledger.courier_account(parties.courier.id)
    assert await ledger.balance(db_session, courier_account) == 5_000
    entries = list(
        await db_session.scalars(
            select(LedgerEntry).where(LedgerEntry.event_key == f"courier_bonus:{body['id']}")
        )
    )
    assert sorted((e.account, e.entry_type, e.amount_santim) for e in entries) == sorted(
        [
            (PLATFORM_ACCOUNT, LedgerEntryType.ADJUSTMENT, -5_000),
            (courier_account, LedgerEntryType.ADJUSTMENT, 5_000),
        ]
    )
    audit = await db_session.scalar(
        select(AuditLog).where(AuditLog.action == "courier_bonus.grant")
    )
    assert audit is not None
    assert audit.entity_id == uuid.UUID(body["id"])
    assert audit.after == {
        "courier_id": str(parties.courier.id),
        "amount_santim": 5_000,
        "reason": "Top courier of the week",
    }


async def test_bonus_is_listed_for_admin_and_courier_and_can_be_paid_out(
    client: AsyncClient, parties: Parties, admin_headers: dict[str, str], auth_headers: Headers
) -> None:
    await client.post(bonuses_url(parties.courier.id), json=BONUS, headers=idem(admin_headers))

    admin_list = await client.get(bonuses_url(parties.courier.id), headers=admin_headers)
    mine = await client.get(MY_BONUSES_URL, headers=auth_headers(parties.courier_user))
    payout = await client.post(
        ADMIN_PAYOUTS_URL,
        json={
            "party_type": "courier",
            "party_id": str(parties.courier.id),
            "amount_santim": 5_000,
            "period_start": "2026-12-01",
            "period_end": "2026-12-07",
        },
        headers=idem(admin_headers),
    )

    assert admin_list.status_code == 200
    [listed] = admin_list.json()["items"]
    assert listed["amount_santim"] == 5_000
    assert listed["granted_by_admin_id"] == str(parties.admin.id)
    assert mine.status_code == 200
    assert [(b["amount_santim"], b["reason"]) for b in mine.json()["items"]] == [
        (5_000, "Top courier of the week")
    ]
    assert "granted_by_admin_id" not in mine.json()["items"][0]
    # All of the bonus is available to pay out.
    assert payout.status_code == 201


async def test_retry_with_the_same_key_grants_once(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    admin_headers: dict[str, str],
) -> None:
    headers = idem(admin_headers, "bonus-1")

    first = await client.post(bonuses_url(parties.courier.id), json=BONUS, headers=headers)
    again = await client.post(bonuses_url(parties.courier.id), json=BONUS, headers=headers)

    assert first.status_code == again.status_code == 201
    assert first.json()["id"] == again.json()["id"]
    count = len(list(await db_session.scalars(select(CourierBonus))))
    assert count == 1
    assert await ledger.balance(db_session, ledger.courier_account(parties.courier.id)) == 5_000


async def test_finance_may_grant(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    finance = await make_admin(user_factory, db_session, "finance")

    response = await client.post(
        bonuses_url(parties.courier.id), json=BONUS, headers=idem(auth_headers(finance))
    )

    assert response.status_code == 201


@pytest.mark.parametrize(
    "body",
    [
        {"amount_santim": 0, "reason": "x"},
        {"amount_santim": 1_000_001, "reason": "Too much"},
        {"amount_santim": 5_000, "reason": "   "},
        {"amount_santim": 5_000},
        {"amount_santim": 5_000, "reason": "x" * 201},
    ],
)
async def test_validation(
    client: AsyncClient, parties: Parties, admin_headers: dict[str, str], body: dict[str, object]
) -> None:
    response = await client.post(
        bonuses_url(parties.courier.id), json=body, headers=idem(admin_headers)
    )

    assert response.status_code == 422


async def test_needs_an_idempotency_key(
    client: AsyncClient, parties: Parties, admin_headers: dict[str, str]
) -> None:
    response = await client.post(bonuses_url(parties.courier.id), json=BONUS, headers=admin_headers)

    assert response.status_code == 422


async def test_unknown_courier_is_404(client: AsyncClient, admin_headers: dict[str, str]) -> None:
    missing = uuid.uuid4()

    grant = await client.post(bonuses_url(missing), json=BONUS, headers=idem(admin_headers))
    listing = await client.get(bonuses_url(missing), headers=admin_headers)

    assert grant.status_code == listing.status_code == 404
    assert error_code(grant) == error_code(listing) == "COURIER_NOT_FOUND"


@pytest.mark.parametrize("role", ["operations", "support"])
async def test_grant_needs_finance_payout(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    user_factory: UserFactory,
    auth_headers: Headers,
    role: str,
) -> None:
    admin = await make_admin(user_factory, db_session, role)

    grant = await client.post(
        bonuses_url(parties.courier.id), json=BONUS, headers=idem(auth_headers(admin))
    )

    assert grant.status_code == 403
    assert error_code(grant) == "PERMISSION_DENIED"


async def test_unauthorised_and_wrong_role(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    anonymous_grant = await client.post(bonuses_url(parties.courier.id), json=BONUS)
    as_courier = await client.post(
        bonuses_url(parties.courier.id),
        json=BONUS,
        headers=idem(auth_headers(parties.courier_user)),
    )
    anonymous_mine = await client.get(MY_BONUSES_URL)
    as_customer = await client.get(MY_BONUSES_URL, headers=auth_headers(parties.customer))

    assert anonymous_grant.status_code == anonymous_mine.status_code == 401
    assert as_courier.status_code == as_customer.status_code == 403
