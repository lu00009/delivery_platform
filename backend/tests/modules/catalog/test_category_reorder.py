"""POST /admin/categories/reorder: order the categories under one parent."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.catalog.models import PlatformCategory
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.admins.helpers import make_admin
from tests.modules.catalog.helpers import ADMIN_CATEGORIES_URL, error_code, insert_category

AuthHeaders = Callable[[User], dict[str, str]]
REORDER_URL = f"{ADMIN_CATEGORIES_URL}/reorder"


@pytest.fixture
async def headers(user_factory: UserFactory, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(await user_factory(role=UserRole.ADMIN))


@pytest.fixture
async def family(db_session: AsyncSession) -> tuple[PlatformCategory, list[PlatformCategory]]:
    """A parent with three children (sort_order 0, 1, 2) and a grandchild."""
    parent = await insert_category(db_session, f"p-{uuid.uuid4().hex[:8]}")
    children = [
        await insert_category(
            db_session, f"c{i}-{uuid.uuid4().hex[:8]}", parent=parent, sort_order=i
        )
        for i in range(3)
    ]
    await insert_category(db_session, f"g-{uuid.uuid4().hex[:8]}", parent=children[0])
    return parent, children


def body(parent: PlatformCategory, ids: list[Any]) -> dict[str, Any]:
    return {
        "merchant_category": "food",
        "parent_id": str(parent.id),
        "ordered_ids": [str(i) for i in ids],
    }


async def test_reorder_sets_sort_order_and_audits_each_move(
    client: AsyncClient,
    db_session: AsyncSession,
    headers: dict[str, str],
    family: tuple[PlatformCategory, list[PlatformCategory]],
) -> None:
    parent, (a, b, c) = family

    response = await client.post(
        REORDER_URL, json=body(parent, [c.id, a.id, b.id]), headers=headers
    )

    assert response.status_code == 200, response.text
    assert [(row["id"], row["sort_order"]) for row in response.json()] == [
        (str(c.id), 0),
        (str(a.id), 1),
        (str(b.id), 2),
    ]
    rows = await db_session.execute(
        select(AuditLog.entity_id, AuditLog.before, AuditLog.after).where(
            AuditLog.action == "platform_category.reorder"
        )
    )
    assert {entity: (before, after) for entity, before, after in rows} == {
        c.id: ({"sort_order": 2}, {"sort_order": 0}),
        a.id: ({"sort_order": 0}, {"sort_order": 1}),
        b.id: ({"sort_order": 1}, {"sort_order": 2}),
    }


async def test_reorder_unchanged_writes_no_audit(
    client: AsyncClient,
    db_session: AsyncSession,
    headers: dict[str, str],
    family: tuple[PlatformCategory, list[PlatformCategory]],
) -> None:
    parent, children = family

    response = await client.post(
        REORDER_URL, json=body(parent, [c.id for c in children]), headers=headers
    )

    assert response.status_code == 200
    assert (
        await db_session.scalar(
            select(AuditLog.id).where(AuditLog.action == "platform_category.reorder")
        )
        is None
    )


@pytest.mark.parametrize("case", ["missing", "duplicate", "stranger", "grandchild"])
async def test_reorder_must_list_every_sibling_once(
    client: AsyncClient,
    db_session: AsyncSession,
    headers: dict[str, str],
    family: tuple[PlatformCategory, list[PlatformCategory]],
    case: str,
) -> None:
    parent, (a, b, c) = family
    grandchild = await db_session.scalar(
        select(PlatformCategory).where(PlatformCategory.parent_id == a.id)
    )
    assert grandchild is not None
    ids = {
        "missing": [a.id, b.id],
        "duplicate": [a.id, b.id, c.id, a.id],
        "stranger": [a.id, b.id, uuid.uuid4()],
        "grandchild": [a.id, b.id, c.id, grandchild.id],
    }[case]

    response = await client.post(REORDER_URL, json=body(parent, ids), headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "CATEGORY_REORDER_MISMATCH"
    assert set(response.json()["error"]["details"]["expected_ids"]) == {
        str(a.id),
        str(b.id),
        str(c.id),
    }


@pytest.mark.parametrize(
    "payload",
    [{}, {"merchant_category": "food", "parent_id": None, "ordered_ids": []}],
    ids=["empty", "no-ids"],
)
async def test_reorder_validation(
    client: AsyncClient, headers: dict[str, str], payload: dict[str, Any]
) -> None:
    response = await client.post(REORDER_URL, json=payload, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_reorder_needs_settings_edit(
    client: AsyncClient,
    db_session: AsyncSession,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
    family: tuple[PlatformCategory, list[PlatformCategory]],
) -> None:
    parent, children = family
    payload = body(parent, [c.id for c in children])
    operations = await make_admin(user_factory, db_session, "operations")
    merchant = await user_factory(role=UserRole.MERCHANT_OWNER)

    anonymous = await client.post(REORDER_URL, json=payload)
    as_merchant = await client.post(REORDER_URL, json=payload, headers=auth_headers(merchant))
    as_operations = await client.post(REORDER_URL, json=payload, headers=auth_headers(operations))

    assert anonymous.status_code == 401
    assert as_merchant.status_code == 403
    assert error_code(as_operations) == "PERMISSION_DENIED"
