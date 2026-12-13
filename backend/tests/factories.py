"""Factories that insert rows through the per-test session (rolled back after each test)."""

import itertools
from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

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
        user = User(**fields)
        session.add(user)
        await session.flush()
        return user

    return create_user
