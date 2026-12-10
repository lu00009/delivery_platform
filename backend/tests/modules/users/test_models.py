from datetime import timedelta

import pytest
from sqlalchemy import text, update
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.users.models import Language, User, UserRole, UserStatus
from tests.factories import UserFactory


async def test_new_user_gets_defaults(user_factory: UserFactory) -> None:
    user = await user_factory()

    assert user.id.version == 7
    assert user.status is UserStatus.ACTIVE
    assert user.preferred_language is Language.EN
    assert user.email is None
    assert user.password_hash is None
    assert user.last_login_at is None
    assert user.created_at.utcoffset() == timedelta(0)
    assert user.updated_at == user.created_at


async def test_enums_are_stored_as_lowercase_values(
    db_session: AsyncSession, user_factory: UserFactory
) -> None:
    user = await user_factory(role=UserRole.MERCHANT_STAFF, preferred_language=Language.OM)

    row = (
        await db_session.execute(
            text("SELECT role::text, preferred_language::text FROM users WHERE id = :id"),
            {"id": user.id},
        )
    ).one()

    assert tuple(row) == ("merchant_staff", "om")


async def test_updated_at_changes_on_update(
    db_session: AsyncSession, user_factory: UserFactory
) -> None:
    user = await user_factory()
    # Backdate updated_at; now() is fixed for the whole test transaction.
    await db_session.execute(
        update(User)
        .where(User.id == user.id)
        .values(updated_at=User.created_at - timedelta(days=1))
    )
    await db_session.refresh(user)
    backdated = user.updated_at

    user.full_name = "Renamed"
    await db_session.flush()

    assert user.updated_at > backdated
    assert user.updated_at == user.created_at


@pytest.mark.parametrize(
    "phone",
    ["0911000000", "251911000000", "+0911000000", "+25191 100", "+12345", "+2519110000a"],
)
async def test_phone_must_be_e164(user_factory: UserFactory, phone: str) -> None:
    with pytest.raises(IntegrityError, match="ck_users_phone_e164"):
        await user_factory(phone=phone)


async def test_phone_longer_than_15_digits_is_rejected(user_factory: UserFactory) -> None:
    with pytest.raises(DataError, match="character varying"):
        await user_factory(phone="+2519110000001234")


async def test_phone_is_unique(user_factory: UserFactory) -> None:
    await user_factory(phone="+251911222333")

    with pytest.raises(IntegrityError, match="uq_users_phone"):
        await user_factory(phone="+251911222333")


async def test_email_is_unique_ignoring_case(user_factory: UserFactory) -> None:
    await user_factory(email="Abebe@Example.com")

    with pytest.raises(IntegrityError, match="uq_users_email"):
        await user_factory(email="abebe@example.com")


async def test_many_users_may_have_no_email(user_factory: UserFactory) -> None:
    first = await user_factory(email=None)
    second = await user_factory(email=None)

    assert first.id != second.id


async def test_admin_may_have_password_hash(user_factory: UserFactory) -> None:
    admin = await user_factory(role=UserRole.ADMIN, password_hash="$argon2id$fake")

    assert admin.password_hash == "$argon2id$fake"


@pytest.mark.parametrize("role", [r for r in UserRole if r is not UserRole.ADMIN])
async def test_only_admins_may_have_password_hash(
    user_factory: UserFactory, role: UserRole
) -> None:
    with pytest.raises(IntegrityError, match="ck_users_password_hash_admin_only"):
        await user_factory(role=role, password_hash="$argon2id$fake")


async def test_many_users_may_have_no_phone(user_factory: UserFactory) -> None:
    first = await user_factory(phone=None)
    second = await user_factory(phone=None)

    assert first.phone is second.phone is None
    assert first.phone_verified is False
