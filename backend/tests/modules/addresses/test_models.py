"""Database rules for addresses, independent of the service."""

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.addresses.models import Address, AddressLabel
from app.modules.addresses.repository import point
from app.modules.users.models import User
from tests.factories import UserFactory


def address(user: User, *, is_default: bool) -> Address:
    return Address(
        user_id=user.id,
        label=AddressLabel.HOME,
        location=point(8.54, 39.27),
        address_text="Adama",
        is_default=is_default,
    )


async def test_second_default_for_a_user_is_rejected(
    db_session: AsyncSession, user_factory: UserFactory
) -> None:
    user = await user_factory()
    db_session.add(address(user, is_default=True))
    await db_session.flush()

    db_session.add(address(user, is_default=True))
    with pytest.raises(IntegrityError, match="uq_addresses_user_id_default"):
        await db_session.flush()


async def test_many_non_default_addresses_and_one_default_per_user(
    db_session: AsyncSession, user_factory: UserFactory
) -> None:
    first, second = await user_factory(), await user_factory()

    db_session.add_all(
        [
            address(first, is_default=False),
            address(first, is_default=False),
            address(first, is_default=True),
            address(second, is_default=True),
        ]
    )
    await db_session.flush()


async def test_addresses_are_deleted_with_their_user(
    db_session: AsyncSession, user_factory: UserFactory
) -> None:
    user = await user_factory()
    saved = address(user, is_default=False)
    db_session.add(saved)
    await db_session.flush()

    await db_session.delete(user)
    await db_session.flush()
    db_session.expunge(saved)

    assert await db_session.get(Address, saved.id) is None
