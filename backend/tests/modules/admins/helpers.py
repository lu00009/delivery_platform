import uuid
from collections.abc import Callable

from httpx import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admins.models import AdminRole
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory

AuthHeaders = Callable[[User], dict[str, str]]


def error_code(response: Response) -> str:
    code: str = response.json()["error"]["code"]
    return code


async def role_id(session: AsyncSession, name: str) -> uuid.UUID:
    found = await session.scalar(select(AdminRole.id).where(AdminRole.name == name))
    assert found is not None, name
    return found


async def make_admin(
    user_factory: UserFactory, session: AsyncSession, role: str | None, **overrides: object
) -> User:
    """An admin holding the named system role (``None``: no role, no permissions)."""
    admin_role_id = await role_id(session, role) if role is not None else None
    return await user_factory(role=UserRole.ADMIN, admin_role_id=admin_role_id, **overrides)
