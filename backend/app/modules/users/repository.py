import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.ids import uuid7
from app.modules.users.models import User, UserRole


async def get_by_id(session: AsyncSession, user_id: uuid.UUID) -> User | None:
    return await session.get(User, user_id)


async def get_by_id_for_update(session: AsyncSession, user_id: uuid.UUID) -> User | None:
    """Lock the user row, so changes to the user's login methods run one at a time."""
    return await session.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def get_by_phone(session: AsyncSession, phone: str) -> User | None:
    return await session.scalar(select(User).where(User.phone == phone))


async def get_by_email(session: AsyncSession, email: str) -> User | None:
    return await session.scalar(select(User).where(User.email == email))


async def get_or_create_by_phone(
    session: AsyncSession, phone: str, role: UserRole
) -> tuple[User, bool]:
    """Return ``(user, created)``. Safe when two requests create the same phone at once."""
    inserted_id = await session.scalar(
        insert(User)
        .values(id=uuid7(), phone=phone, role=role)
        .on_conflict_do_nothing(index_elements=[User.phone])
        .returning(User.id)
    )
    user = await get_by_phone(session, phone)
    if user is None:  # impossible: inserted above, or the conflicting row exists
        raise RuntimeError("user vanished after insert")
    return user, inserted_id is not None


async def create_without_phone(
    session: AsyncSession, *, role: UserRole, full_name: str | None
) -> User:
    """A user who signed up with another login method; their phone is verified later."""
    user = User(phone=None, role=role, full_name=full_name)
    session.add(user)
    await session.flush()
    return user
