"""GET /admin/audit-logs: filters by actor, entity, action and local dates."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.dependencies import AdminActor
from app.modules.audit.models import AuditLog
from app.modules.audit.service import record_admin_action
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.admins.helpers import AuthHeaders, error_code, make_admin

AUDIT_URL = "/api/v1/admin/audit-logs"


async def record(
    session: AsyncSession,
    actor: User,
    action: str,
    entity_id: uuid.UUID,
    at: datetime | None = None,
) -> AuditLog:
    entry = await record_admin_action(
        session,
        AdminActor(user=actor, ip="203.0.113.9"),
        action=action,
        entity_type=action.split(".")[0],
        entity_id=entity_id,
        before={"status": "submitted"},
        after={"status": "approved"},
    )
    if at is not None:
        entry.created_at = at
        await session.flush()
    return entry


@pytest.fixture
async def viewer(user_factory: UserFactory, db_session: AsyncSession) -> User:
    return await make_admin(
        user_factory, db_session, "super_admin", full_name="Selam Auditor", email="selam@x.et"
    )


@pytest.fixture
def headers(viewer: User, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(viewer)


async def test_filters(
    client: AsyncClient,
    headers: dict[str, str],
    viewer: User,
    user_factory: UserFactory,
    db_session: AsyncSession,
) -> None:
    other = await make_admin(user_factory, db_session, "operations", email="dawit@x.et")
    merchant_id, courier_id = uuid.uuid4(), uuid.uuid4()
    old = datetime(2026, 1, 10, 9, 0, tzinfo=UTC)  # 12:00 in Adama on 10 January
    first = await record(db_session, viewer, "merchant.approve", merchant_id, at=old)
    second = await record(db_session, other, "courier.suspend", courier_id)
    third = await record(db_session, other, "merchant.reject", merchant_id)

    def ids(response: Any) -> list[str]:
        assert response.status_code == 200, response.text
        return [e["id"] for e in response.json()["items"]]

    newest = await client.get(AUDIT_URL, params={"entity_id": str(merchant_id)}, headers=headers)
    oldest = await client.get(
        AUDIT_URL, params={"entity_id": str(merchant_id), "sort": "created_at"}, headers=headers
    )
    by_actor = await client.get(AUDIT_URL, params={"actor": "dawit"}, headers=headers)
    by_actor_id = await client.get(
        AUDIT_URL,
        params={"actor_user_id": str(other.id), "entity_type": "courier"},
        headers=headers,
    )
    by_action = await client.get(AUDIT_URL, params={"action": "merchant.reject"}, headers=headers)
    by_day = await client.get(
        AUDIT_URL, params={"from": "2026-01-10", "to": "2026-01-10"}, headers=headers
    )

    assert ids(newest) == [str(third.id), str(first.id)]
    assert ids(oldest) == [str(first.id), str(third.id)]
    assert set(ids(by_actor)) >= {str(second.id), str(third.id)}
    assert str(first.id) not in ids(by_actor)
    assert ids(by_actor_id) == [str(second.id)]
    assert str(third.id) in ids(by_action) and str(first.id) not in ids(by_action)
    assert ids(by_day) == [str(first.id)]
    entry = newest.json()["items"][1]
    assert entry["actor"] == {
        "id": str(viewer.id),
        "full_name": "Selam Auditor",
        "email": "selam@x.et",
    }
    assert entry["before"] == {"status": "submitted"}
    assert entry["ip"] == "203.0.113.9"


async def test_day_boundaries_are_local(
    client: AsyncClient, headers: dict[str, str], viewer: User, db_session: AsyncSession
) -> None:
    # 21:30 UTC on 10 January is 00:30 on 11 January in Adama (UTC+3).
    late = await record(
        db_session,
        viewer,
        "zone.update",
        uuid.uuid4(),
        at=datetime(2026, 1, 10, 21, 30, tzinfo=UTC),
    )

    on_10th = await client.get(
        AUDIT_URL, params={"to": "2026-01-10", "from": "2026-01-10"}, headers=headers
    )
    on_11th = await client.get(
        AUDIT_URL, params={"from": "2026-01-11", "to": "2026-01-11"}, headers=headers
    )

    assert str(late.id) not in [e["id"] for e in on_10th.json()["items"]]
    assert str(late.id) in [e["id"] for e in on_11th.json()["items"]]


async def test_entity_types(
    client: AsyncClient, headers: dict[str, str], viewer: User, db_session: AsyncSession
) -> None:
    await record(db_session, viewer, "payout.cancel", uuid.uuid4())

    response = await client.get(f"{AUDIT_URL}/entity-types", headers=headers)

    assert response.status_code == 200
    assert "payout" in response.json()


@pytest.mark.parametrize(
    "params",
    [
        {"from": "2026-02-02", "to": "2026-02-01"},
        {"from": "yesterday"},
        {"actor_user_id": "nope"},
        {"sort": "action"},
        {"page_size": 0},
    ],
)
async def test_validation_errors(
    client: AsyncClient, headers: dict[str, str], params: dict[str, Any]
) -> None:
    response = await client.get(AUDIT_URL, params=params, headers=headers)

    assert response.status_code == 422
    expected = "INVALID_DATE_RANGE" if "to" in params else "VALIDATION_FAILED"
    assert error_code(response) == expected


async def test_unauthorised_and_forbidden(
    client: AsyncClient,
    auth_headers: AuthHeaders,
    user_factory: UserFactory,
    db_session: AsyncSession,
) -> None:
    operations = await make_admin(user_factory, db_session, "operations")
    merchant = await user_factory(role=UserRole.MERCHANT_OWNER)

    assert (await client.get(AUDIT_URL)).status_code == 401
    assert (await client.get(AUDIT_URL, headers=auth_headers(merchant))).status_code == 403
    denied = await client.get(AUDIT_URL, headers=auth_headers(operations))
    assert (denied.status_code, error_code(denied)) == (403, "PERMISSION_DENIED")
    assert (
        await client.get(
            AUDIT_URL,
            params={"from": str(datetime.now(UTC).date() - timedelta(days=1))},
            headers=auth_headers(operations),
        )
    ).status_code == 403
