"""Fixtures for the parcel tests: an Adama zone, parcels enabled and a sender."""

from collections.abc import Callable

import pytest
from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.browse.router import utc_now
from app.modules.platform_settings.models import PlatformSettings
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.checkout.helpers import insert_zone
from tests.modules.parcels.helpers import WEDNESDAY_10_00, set_parcel_settings

Headers = Callable[[User], dict[str, str]]


@pytest.fixture
def fixed_now(app: FastAPI) -> None:
    app.dependency_overrides[utc_now] = lambda: WEDNESDAY_10_00


@pytest.fixture
async def platform(db_session: AsyncSession, redis: Redis) -> PlatformSettings:
    """An active Adama zone and a settings version with parcels enabled.

    ``redis`` empties the test Redis database, settings cache included.
    """
    await insert_zone(db_session)
    return await set_parcel_settings(db_session, enabled=True)


@pytest.fixture
async def sender(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.CUSTOMER)


@pytest.fixture
def headers(sender: User, auth_headers: Headers) -> dict[str, str]:
    return auth_headers(sender)
