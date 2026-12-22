"""Fixtures for the paid parcel flow: the fake payment provider, couriers and admins."""

from collections.abc import Callable

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.dispatch.geo import CourierGeo
from app.modules.payments.providers import FakeProvider
from app.modules.payments.router import get_payment_provider
from app.modules.platform_settings.models import PlatformSettings
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.admins.helpers import make_admin
from tests.modules.parcels.flow.helpers import (
    FLOW_SETTINGS,
    Assigned,
    accept_through_api,
    add_courier,
    paid_parcel,
)
from tests.modules.parcels.helpers import set_parcel_settings

Headers = Callable[[User], dict[str, str]]

pytestmark = pytest.mark.usefixtures("fixed_now")


@pytest.fixture
async def platform(platform: PlatformSettings, db_session: AsyncSession) -> PlatformSettings:
    """The parcel tests' platform with known fees, waits and on-foot limit."""
    return await set_parcel_settings(db_session, **FLOW_SETTINGS)


@pytest.fixture
def fake(redis: Redis) -> FakeProvider:
    """The fake provider; refunds through it are ``processed`` at once."""
    return FakeProvider(redis, "http://api.test")


@pytest.fixture(autouse=True)
def wire_app(app: FastAPI, fake: FakeProvider, fixed_now: None, platform: PlatformSettings) -> None:
    """Every request pays through ``fake``, at the fixed time, with the flow's settings."""
    app.dependency_overrides[get_payment_provider] = lambda: fake


@pytest.fixture
def geo(redis: Redis) -> CourierGeo:
    return CourierGeo(redis)


@pytest.fixture
async def admin(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.ADMIN)


@pytest.fixture
def admin_headers(admin: User, auth_headers: Headers) -> dict[str, str]:
    return auth_headers(admin)


@pytest.fixture
async def support_headers(
    user_factory: UserFactory, db_session: AsyncSession, auth_headers: Headers
) -> dict[str, str]:
    """An admin who may view orders and parcels but not change them."""
    return auth_headers(await make_admin(user_factory, db_session, "support"))


@pytest.fixture
async def assigned(
    client: AsyncClient,
    db_session: AsyncSession,
    headers: dict[str, str],
    fake: FakeProvider,
    geo: CourierGeo,
    auth_headers: Headers,
) -> Assigned:
    """A paid small parcel a motorbike courier has just accepted."""
    parcel_id = await paid_parcel(client, db_session, headers, fake)
    rider = await add_courier(db_session, geo)
    rider_headers = auth_headers(rider.user)
    await accept_through_api(client, db_session, geo, parcel_id, rider, rider_headers)
    return Assigned(parcel_id, rider, rider_headers)
