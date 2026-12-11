"""Fixtures for checkout tests on the per-test (rolled back) connection.

Not autouse: ``test_concurrency.py`` runs on real, committed connections and
must not pull in ``app`` or ``db_session``. Other modules opt in with
``pytestmark = pytest.mark.usefixtures("fixed_now", "platform")``.
"""

from collections.abc import Callable

import pytest
from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.addresses.models import Address
from app.modules.browse.router import utc_now
from app.modules.catalog.models import Product
from app.modules.merchants.models import Merchant
from app.modules.platform_settings.models import PlatformSettings
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.checkout.helpers import (
    SERVICE_FEE,
    WEDNESDAY_10_00,
    insert_address,
    insert_shop,
    insert_zone,
    set_platform_settings,
)

Headers = Callable[[User], dict[str, str]]


@pytest.fixture
def fixed_now(app: FastAPI) -> None:
    app.dependency_overrides[utc_now] = lambda: WEDNESDAY_10_00


@pytest.fixture
async def platform(db_session: AsyncSession, redis: Redis) -> PlatformSettings:
    """An active Adama zone and a settings version with a service fee.

    ``redis`` empties the test Redis database, settings cache included.
    """
    await insert_zone(db_session)
    return await set_platform_settings(db_session, service_fee_santim=SERVICE_FEE)


@pytest.fixture
async def customer(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.CUSTOMER)


@pytest.fixture
def headers(customer: User, auth_headers: Headers) -> dict[str, str]:
    return auth_headers(customer)


@pytest.fixture
async def owner(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.MERCHANT_OWNER)


@pytest.fixture
async def address(db_session: AsyncSession, customer: User) -> Address:
    return await insert_address(db_session, customer)


@pytest.fixture
async def shop(db_session: AsyncSession, owner: User) -> tuple[Merchant, Product]:
    """Adama Burger House, open all week, with one 250.00 ETB product."""
    return await insert_shop(db_session, owner)


@pytest.fixture
def burger(shop: tuple[Merchant, Product]) -> Product:
    return shop[1]
