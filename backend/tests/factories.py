"""Factories that insert rows through the per-test session (rolled back after each test)."""

import itertools
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admins.models import AdminRole
from app.modules.admins.permissions import SUPER_ADMIN
from app.modules.users.models import User, UserRole

# Unique per test session; the counter never resets, so phones never collide.
_sequence = itertools.count(1)


class UserFactory(Protocol):
    async def __call__(self, **overrides: Any) -> User: ...


def make_user_factory(session: AsyncSession) -> UserFactory:
    async def create_user(**overrides: Any) -> User:
        n = next(_sequence)
        fields: dict[str, Any] = {
            "phone": f"+2519{n:08d}",
            "full_name": f"Test User {n}",
            "role": UserRole.CUSTOMER,
        }
        fields.update(overrides)
        # Admins get the super_admin role unless the test names another (or None).
        if fields["role"] is UserRole.ADMIN and "admin_role_id" not in fields:
            fields["admin_role_id"] = await session.scalar(
                select(AdminRole.id).where(AdminRole.name == SUPER_ADMIN)
            )
        user = User(**fields)
        session.add(user)
        await session.flush()
        return user

    return create_user
