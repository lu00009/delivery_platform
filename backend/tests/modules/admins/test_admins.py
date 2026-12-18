"""Admin users: list, create, assign a role, deactivate and reactivate (all audited)."""

import uuid
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admins.models import AdminRole
from app.modules.audit.models import AuditLog
from app.modules.auth.models import RefreshToken
from app.modules.users.models import User, UserRole, UserStatus
from tests.factories import UserFactory
from tests.modules.admins.helpers import AuthHeaders, error_code, make_admin, role_id
from tests.modules.auth.helpers import ADMIN_LOGIN_URL

ADMINS_URL = "/api/v1/admin/admins"
ROLES_URL = "/api/v1/admin/roles"
PASSWORD = "correct horse battery staple"


def admin_url(admin_id: object, action: str = "") -> str:
    return f"{ADMINS_URL}/{admin_id}" + (f"/{action}" if action else "")


@pytest.fixture
async def manager(user_factory: UserFactory, db_session: AsyncSession) -> User:
    return await make_admin(user_factory, db_session, "super_admin")


@pytest.fixture
def headers(manager: User, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(manager)


async def create_body(session: AsyncSession, **overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "email": "new.admin@example.com",
        "phone": "0911000555",
        "full_name": "Hana Bekele",
        "password": PASSWORD,
        "role_id": str(await role_id(session, "support")),
    }
    body.update(overrides)
    return body


async def audit_rows(session: AsyncSession, admin_id: uuid.UUID) -> list[AuditLog]:
    result = await session.scalars(
        select(AuditLog)
        .where(AuditLog.entity_type == "admin", AuditLog.entity_id == admin_id)
        .order_by(AuditLog.created_at, AuditLog.id)
    )
    return list(result)


# ---------------------------------------------------------------------------
# Roles and list


async def test_list_roles(
    client: AsyncClient,
    headers: dict[str, str],
    user_factory: UserFactory,
    db_session: AsyncSession,
) -> None:
    await make_admin(user_factory, db_session, "finance")

    response = await client.get(ROLES_URL, headers=headers)

    assert response.status_code == 200, response.text
    roles = {r["name"]: r for r in response.json()}
    assert set(roles) >= {"super_admin", "operations", "finance", "support"}
    assert roles["finance"]["admin_count"] >= 1
    assert "finance.payout" in roles["finance"]["permissions"]
    assert roles["support"]["is_system"] is True


async def test_list_admins_search_filter_sort(
    client: AsyncClient,
    headers: dict[str, str],
    user_factory: UserFactory,
    db_session: AsyncSession,
) -> None:
    alpha = await make_admin(
        user_factory, db_session, "support", full_name="Alpha Ops", email="alpha@x.et"
    )
    beta = await make_admin(
        user_factory,
        db_session,
        "finance",
        full_name="Beta Ops",
        email="beta@x.et",
        status=UserStatus.SUSPENDED,
    )
    await user_factory(role=UserRole.CUSTOMER, full_name="Gamma Ops")

    by_name = await client.get(
        ADMINS_URL, params={"q": "ops", "sort": "full_name"}, headers=headers
    )
    suspended = await client.get(ADMINS_URL, params={"status": "suspended"}, headers=headers)
    finance = await client.get(
        ADMINS_URL, params={"role_id": str(await role_id(db_session, "finance"))}, headers=headers
    )

    assert by_name.status_code == 200, by_name.text
    assert [a["id"] for a in by_name.json()["items"]] == [str(alpha.id), str(beta.id)]
    assert by_name.json()["items"][0]["role"]["name"] == "support"
    assert str(beta.id) in [a["id"] for a in suspended.json()["items"]]
    assert str(alpha.id) not in [a["id"] for a in suspended.json()["items"]]
    assert [a["id"] for a in finance.json()["items"]] == [str(beta.id)]


@pytest.mark.parametrize(
    "params", [{"status": "gone"}, {"sort": "phone"}, {"q": ""}, {"page_size": 51}]
)
async def test_list_admins_validation_error(
    client: AsyncClient, headers: dict[str, str], params: dict[str, Any]
) -> None:
    response = await client.get(ADMINS_URL, params=params, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_unauthorised_and_forbidden(
    client: AsyncClient,
    auth_headers: AuthHeaders,
    user_factory: UserFactory,
    db_session: AsyncSession,
) -> None:
    operations = await make_admin(user_factory, db_session, "operations")
    customer = await user_factory(role=UserRole.CUSTOMER)

    for method, url in (("GET", ADMINS_URL), ("POST", ADMINS_URL), ("GET", ROLES_URL)):
        assert (await client.request(method, url, json={})).status_code == 401
        wrong_role = await client.request(method, url, json={}, headers=auth_headers(customer))
        assert wrong_role.status_code == 403
        no_permission = await client.request(method, url, json={}, headers=auth_headers(operations))
        assert no_permission.status_code == 403
        assert error_code(no_permission) == "PERMISSION_DENIED"


async def test_get_admin_and_not_found(
    client: AsyncClient,
    headers: dict[str, str],
    user_factory: UserFactory,
    db_session: AsyncSession,
) -> None:
    admin = await make_admin(user_factory, db_session, "support")
    customer = await user_factory(role=UserRole.CUSTOMER)

    found = await client.get(admin_url(admin.id), headers=headers)
    not_admin = await client.get(admin_url(customer.id), headers=headers)
    missing = await client.get(admin_url(uuid.uuid4()), headers=headers)

    assert found.status_code == 200
    assert found.json()["role"]["name"] == "support"
    assert (not_admin.status_code, error_code(not_admin)) == (404, "ADMIN_NOT_FOUND")
    assert missing.status_code == 404


# ---------------------------------------------------------------------------
# Create


async def test_create_admin_who_can_log_in(
    client: AsyncClient, headers: dict[str, str], manager: User, db_session: AsyncSession
) -> None:
    response = await client.post(ADMINS_URL, json=await create_body(db_session), headers=headers)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["email"] == "new.admin@example.com"
    assert body["phone"] == "+251911000555"
    assert body["role"]["name"] == "support"
    assert body["status"] == "active"
    login = await client.post(
        ADMIN_LOGIN_URL, json={"email": "new.admin@example.com", "password": PASSWORD}
    )
    assert login.status_code == 200, login.text
    [row] = await audit_rows(db_session, uuid.UUID(body["id"]))
    assert row.action == "admin.create"
    assert row.actor_user_id == manager.id
    assert row.after == {"status": "active", "role": "support", "email": "new.admin@example.com"}
    assert PASSWORD not in str(row.after)


@pytest.mark.parametrize(
    "overrides",
    [
        {"password": "short"},
        {"email": "not-an-email"},
        {"role_id": "nope"},
        {"full_name": ""},
        {"extra": 1},
    ],
)
async def test_create_admin_validation_error(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    overrides: dict[str, Any],
) -> None:
    response = await client.post(
        ADMINS_URL, json=await create_body(db_session, **overrides), headers=headers
    )

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_create_admin_unknown_role_or_bad_phone(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    unknown_role = await client.post(
        ADMINS_URL, json=await create_body(db_session, role_id=str(uuid.uuid4())), headers=headers
    )
    bad_phone = await client.post(
        ADMINS_URL, json=await create_body(db_session, phone="12345"), headers=headers
    )

    assert (unknown_role.status_code, error_code(unknown_role)) == (422, "ADMIN_ROLE_NOT_FOUND")
    assert bad_phone.status_code == 422


async def test_create_admin_duplicate_email(
    client: AsyncClient,
    headers: dict[str, str],
    user_factory: UserFactory,
    db_session: AsyncSession,
) -> None:
    await user_factory(email="new.admin@example.com")

    response = await client.post(ADMINS_URL, json=await create_body(db_session), headers=headers)

    assert (response.status_code, error_code(response)) == (409, "EMAIL_TAKEN")


# ---------------------------------------------------------------------------
# Role


async def test_assign_role(
    client: AsyncClient,
    headers: dict[str, str],
    user_factory: UserFactory,
    db_session: AsyncSession,
) -> None:
    admin = await make_admin(user_factory, db_session, "support")
    finance_id = await role_id(db_session, "finance")

    response = await client.put(
        admin_url(admin.id, "role"), json={"role_id": str(finance_id)}, headers=headers
    )

    assert response.status_code == 200, response.text
    assert response.json()["role"] == {"id": str(finance_id), "name": "finance"}
    [row] = await audit_rows(db_session, admin.id)
    assert row.action == "admin.assign_role"
    assert (row.before, row.after) == (
        {"status": "active", "role": "support"},
        {"status": "active", "role": "finance"},
    )


async def test_assign_role_errors(
    client: AsyncClient,
    headers: dict[str, str],
    manager: User,
    db_session: AsyncSession,
) -> None:
    support_id = str(await role_id(db_session, "support"))

    own = await client.put(
        admin_url(manager.id, "role"), json={"role_id": support_id}, headers=headers
    )
    missing = await client.put(
        admin_url(uuid.uuid4(), "role"), json={"role_id": support_id}, headers=headers
    )
    invalid = await client.put(admin_url(manager.id, "role"), json={}, headers=headers)

    assert (own.status_code, error_code(own)) == (409, "SELF_CHANGE_NOT_ALLOWED")
    assert (missing.status_code, error_code(missing)) == (404, "ADMIN_NOT_FOUND")
    assert invalid.status_code == 422


async def test_last_super_admin_is_kept(
    client: AsyncClient,
    auth_headers: AuthHeaders,
    user_factory: UserFactory,
    db_session: AsyncSession,
) -> None:
    # Every other active super admin is deactivated, so only `last` is left; an
    # admin whose role holds admins.manage but is not super_admin acts on them.
    super_id = await role_id(db_session, "super_admin")
    others = await db_session.scalars(
        select(User).where(User.admin_role_id == super_id, User.status == UserStatus.ACTIVE)
    )
    for other in others:
        other.status = UserStatus.SUSPENDED
    last = await make_admin(user_factory, db_session, "super_admin")
    manager = await make_admin(user_factory, db_session, None)
    # A custom role holding admins.manage only.
    custom = AdminRole(name=f"admins-{uuid.uuid4().hex[:8]}", permissions=["admins.manage"])
    db_session.add(custom)
    await db_session.flush()
    manager.admin_role_id = custom.id
    await db_session.flush()
    headers = auth_headers(manager)

    demote = await client.put(
        admin_url(last.id, "role"),
        json={"role_id": str(await role_id(db_session, "support"))},
        headers=headers,
    )
    deactivate = await client.post(admin_url(last.id, "deactivate"), headers=headers)

    assert (demote.status_code, error_code(demote)) == (409, "LAST_SUPER_ADMIN")
    assert (deactivate.status_code, error_code(deactivate)) == (409, "LAST_SUPER_ADMIN")


# ---------------------------------------------------------------------------
# Deactivate and reactivate


async def test_deactivate_signs_out_and_reactivate(
    client: AsyncClient,
    headers: dict[str, str],
    auth_headers: AuthHeaders,
    user_factory: UserFactory,
    db_session: AsyncSession,
) -> None:
    created = await client.post(ADMINS_URL, json=await create_body(db_session), headers=headers)
    admin_id = created.json()["id"]
    login = await client.post(
        ADMIN_LOGIN_URL, json={"email": "new.admin@example.com", "password": PASSWORD}
    )
    access = {"Authorization": f"Bearer {login.json()['access_token']}"}

    deactivated = await client.post(admin_url(admin_id, "deactivate"), headers=headers)
    again = await client.post(admin_url(admin_id, "deactivate"), headers=headers)
    me = await client.get("/api/v1/admin/me", headers=access)
    relogin = await client.post(
        ADMIN_LOGIN_URL, json={"email": "new.admin@example.com", "password": PASSWORD}
    )
    tokens = await db_session.scalars(
        select(RefreshToken).where(RefreshToken.user_id == uuid.UUID(admin_id))
    )

    assert deactivated.status_code == 200, deactivated.text
    assert deactivated.json()["status"] == "suspended"
    assert (again.status_code, error_code(again)) == (409, "INVALID_ADMIN_STATUS")
    assert (me.status_code, error_code(me)) == (403, "ACCOUNT_SUSPENDED")
    assert relogin.status_code == 403
    assert all(t.revoked_at is not None for t in tokens)

    reactivated = await client.post(admin_url(admin_id, "reactivate"), headers=headers)

    assert reactivated.status_code == 200
    assert reactivated.json()["status"] == "active"
    actions = [r.action for r in await audit_rows(db_session, uuid.UUID(admin_id))]
    assert actions == ["admin.create", "admin.deactivate", "admin.reactivate"]


async def test_cannot_deactivate_yourself(
    client: AsyncClient, headers: dict[str, str], manager: User
) -> None:
    response = await client.post(admin_url(manager.id, "deactivate"), headers=headers)

    assert (response.status_code, error_code(response)) == (409, "SELF_CHANGE_NOT_ALLOWED")


async def test_deactivate_not_found(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.post(admin_url(uuid.uuid4(), "deactivate"), headers=headers)

    assert (response.status_code, error_code(response)) == (404, "ADMIN_NOT_FOUND")
