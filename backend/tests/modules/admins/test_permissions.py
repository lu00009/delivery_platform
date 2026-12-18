"""Admin roles and permissions: every /admin route requires one, roles grant them."""

from collections.abc import Iterable, Iterator

import pytest
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.routing import BaseRoute

from app.core.config import get_settings
from app.main import create_app
from app.modules.admins.models import AdminRole
from app.modules.admins.permissions import (
    FINANCE,
    OPERATIONS,
    SUPER_ADMIN,
    SUPPORT,
    SYSTEM_ROLES,
    Permission,
)
from app.modules.merchants.models import MerchantStatus
from app.modules.users.models import UserRole
from tests.factories import UserFactory
from tests.modules.admins.helpers import AuthHeaders, error_code, make_admin
from tests.modules.merchants.helpers import insert_merchant

ME_URL = "/api/v1/admin/me"
# Any admin may read their own permissions; every other /admin route needs one.
PERMISSION_FREE_ROUTES = {"/admin/me"}


def _requires_permission(dependant: Dependant) -> bool:
    return any(
        getattr(dep.call, "required_permissions", None) or _requires_permission(dep)
        for dep in dependant.dependencies
    )


def _api_routes(routes: Iterable[BaseRoute]) -> Iterator[APIRoute]:
    """Every APIRoute, also inside included routers (FastAPI keeps those nested)."""
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        elif (nested := getattr(route, "original_router", None)) is not None:
            yield from _api_routes(nested.routes)


def test_every_admin_route_requires_a_permission() -> None:
    # Paths are the routers' own (without the /api/v1 prefix of the API router).
    routes = [
        r for r in _api_routes(create_app(get_settings()).routes) if r.path.startswith("/admin")
    ]

    assert len(routes) > 40
    missing = [
        f"{sorted(r.methods or ())} {r.path}"
        for r in routes
        if r.path not in PERMISSION_FREE_ROUTES and not _requires_permission(r.dependant)
    ]
    assert missing == []


async def test_system_roles_are_seeded(db_session: AsyncSession) -> None:
    roles = {r.name: r for r in await db_session.scalars(select(AdminRole))}

    for name, (description, permissions) in SYSTEM_ROLES.items():
        assert roles[name].is_system
        assert roles[name].description == description
        assert set(roles[name].permissions) == {p.value for p in permissions}
    assert set(roles[SUPER_ADMIN].permissions) == {p.value for p in Permission}


# ---------------------------------------------------------------------------
# GET /admin/me


async def test_me_lists_role_and_permissions(
    client: AsyncClient,
    auth_headers: AuthHeaders,
    user_factory: UserFactory,
    db_session: AsyncSession,
) -> None:
    admin = await make_admin(user_factory, db_session, SUPPORT, email="s@example.com")

    response = await client.get(ME_URL, headers=auth_headers(admin))

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["id"] == str(admin.id)
    assert body["email"] == "s@example.com"
    assert body["role"]["name"] == SUPPORT
    assert body["permissions"] == sorted(p.value for p in SYSTEM_ROLES[SUPPORT][1])


async def test_me_without_role_has_no_permissions(
    client: AsyncClient,
    auth_headers: AuthHeaders,
    user_factory: UserFactory,
    db_session: AsyncSession,
) -> None:
    admin = await make_admin(user_factory, db_session, None)

    response = await client.get(ME_URL, headers=auth_headers(admin))

    assert response.status_code == 200
    assert response.json()["role"] is None
    assert response.json()["permissions"] == []


async def test_me_unauthorised_and_forbidden(
    client: AsyncClient, auth_headers: AuthHeaders, user_factory: UserFactory
) -> None:
    customer = await user_factory(role=UserRole.CUSTOMER)

    assert (await client.get(ME_URL)).status_code == 401
    forbidden = await client.get(ME_URL, headers=auth_headers(customer))
    assert forbidden.status_code == 403
    assert error_code(forbidden) == "FORBIDDEN"


# ---------------------------------------------------------------------------
# Enforcement


@pytest.mark.parametrize(
    ("role", "can_view", "can_approve"),
    [
        (SUPER_ADMIN, True, True),
        (OPERATIONS, True, True),
        (FINANCE, True, False),
        (SUPPORT, True, False),
        (None, False, False),
    ],
)
async def test_roles_grant_merchant_actions(
    client: AsyncClient,
    auth_headers: AuthHeaders,
    user_factory: UserFactory,
    db_session: AsyncSession,
    role: str | None,
    can_view: bool,
    can_approve: bool,
) -> None:
    admin = await make_admin(user_factory, db_session, role)
    owner = await user_factory(role=UserRole.MERCHANT_OWNER)
    merchant = await insert_merchant(db_session, owner, status=MerchantStatus.SUBMITTED)
    headers = auth_headers(admin)

    listed = await client.get("/api/v1/admin/merchants", headers=headers)
    approved = await client.post(f"/api/v1/admin/merchants/{merchant.id}/approve", headers=headers)

    assert listed.status_code == (200 if can_view else 403)
    assert approved.status_code == (200 if can_approve else 403)
    if not can_approve:
        assert error_code(approved) == "PERMISSION_DENIED"
        assert approved.json()["error"]["details"] == {"required": ["merchants.approve"]}


@pytest.mark.parametrize(
    ("role", "url", "allowed"),
    [
        (FINANCE, "/api/v1/admin/refunds", True),
        (SUPPORT, "/api/v1/admin/refunds", False),
        (OPERATIONS, "/api/v1/admin/payouts", False),
        (FINANCE, "/api/v1/admin/settings", False),
        (SUPER_ADMIN, "/api/v1/admin/settings", True),
        (SUPPORT, "/api/v1/admin/complaints", True),
        (FINANCE, "/api/v1/admin/complaints", False),
        (OPERATIONS, "/api/v1/admin/audit-logs", False),
        (SUPER_ADMIN, "/api/v1/admin/audit-logs", True),
        (SUPPORT, "/api/v1/admin/stats/overview", True),
    ],
)
async def test_permissions_across_modules(
    client: AsyncClient,
    auth_headers: AuthHeaders,
    user_factory: UserFactory,
    db_session: AsyncSession,
    role: str,
    url: str,
    allowed: bool,
) -> None:
    admin = await make_admin(user_factory, db_session, role)

    response = await client.get(url, headers=auth_headers(admin))

    assert response.status_code == (200 if allowed else 403), response.text
