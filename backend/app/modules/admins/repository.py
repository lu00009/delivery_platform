import uuid
from collections.abc import Sequence
from enum import StrEnum
from typing import Any

from sqlalchemy import Select, UnaryExpression, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admins.models import AdminRole
from app.modules.users.models import User, UserRole, UserStatus


class AdminSort(StrEnum):
    CREATED_AT = "created_at"
    CREATED_AT_DESC = "-created_at"
    NAME = "full_name"
    NAME_DESC = "-full_name"
    EMAIL = "email"
    EMAIL_DESC = "-email"
    LAST_LOGIN_AT_DESC = "-last_login_at"


_ADMIN_ORDER: dict[AdminSort, tuple[UnaryExpression[Any], ...]] = {
    AdminSort.CREATED_AT: (User.created_at.asc(), User.id.asc()),
    AdminSort.CREATED_AT_DESC: (User.created_at.desc(), User.id.desc()),
    AdminSort.NAME: (User.full_name.asc().nulls_last(), User.id.asc()),
    AdminSort.NAME_DESC: (User.full_name.desc().nulls_last(), User.id.desc()),
    AdminSort.EMAIL: (User.email.asc(), User.id.asc()),
    AdminSort.EMAIL_DESC: (User.email.desc(), User.id.desc()),
    AdminSort.LAST_LOGIN_AT_DESC: (User.last_login_at.desc().nulls_last(), User.id.desc()),
}


async def get_role(session: AsyncSession, role_id: uuid.UUID) -> AdminRole | None:
    return await session.get(AdminRole, role_id)


async def get_role_by_name(session: AsyncSession, name: str) -> AdminRole | None:
    return await session.scalar(select(AdminRole).where(AdminRole.name == name))


async def list_roles(session: AsyncSession) -> list[AdminRole]:
    return list(await session.scalars(select(AdminRole).order_by(AdminRole.name)))


async def get_admin(
    session: AsyncSession, user_id: uuid.UUID, *, for_update: bool = False
) -> User | None:
    statement = select(User).where(User.id == user_id, User.role == UserRole.ADMIN)
    if for_update:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    return await session.scalar(statement)


def _admins_query(
    *, q: str | None, status: UserStatus | None, role_id: uuid.UUID | None
) -> Select[User]:
    statement = select(User).where(User.role == UserRole.ADMIN)
    if q:
        statement = statement.where(
            or_(
                User.full_name.icontains(q, autoescape=True),
                User.email.icontains(q, autoescape=True),
            )
        )
    if status is not None:
        statement = statement.where(User.status == status)
    if role_id is not None:
        statement = statement.where(User.admin_role_id == role_id)
    return statement


async def list_admins(
    session: AsyncSession,
    *,
    q: str | None,
    status: UserStatus | None,
    role_id: uuid.UUID | None,
    sort: AdminSort,
    limit: int,
    offset: int,
) -> list[User]:
    statement = (
        _admins_query(q=q, status=status, role_id=role_id)
        .order_by(*_ADMIN_ORDER[sort])
        .limit(limit)
        .offset(offset)
    )
    return list(await session.scalars(statement))


async def lock_active_role_holders(
    session: AsyncSession, role_id: uuid.UUID
) -> Sequence[uuid.UUID]:
    """Lock and return the active admins holding ``role_id`` (to keep at least one super admin)."""
    result = await session.scalars(
        select(User.id)
        .where(
            User.role == UserRole.ADMIN,
            User.status == UserStatus.ACTIVE,
            User.admin_role_id == role_id,
        )
        .order_by(User.id)
        .with_for_update()
    )
    return list(result)


async def count_admins_by_role(session: AsyncSession) -> dict[uuid.UUID, int]:
    rows = await session.execute(
        select(User.admin_role_id, func.count())
        .where(User.role == UserRole.ADMIN, User.admin_role_id.is_not(None))
        .group_by(User.admin_role_id)
    )
    return {role_id: count for role_id, count in rows if role_id is not None}
