from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.dispatch.geo import CourierGeo
from app.modules.users.models import User
from tests.modules.orders.conftest import live  # noqa: F401  (the fixture, for real connections)
from tests.modules.orders.helpers import Parties, insert_parties

Headers = Callable[[User], dict[str, str]]


@pytest.fixture
async def parties(db_session: AsyncSession) -> Parties:
    return await insert_parties(db_session)


@pytest.fixture
def geo(redis: Redis) -> CourierGeo:
    """The GEO set on the test Redis database (emptied around each test by ``redis``)."""
    return CourierGeo(redis)


@pytest.fixture
def now() -> datetime:
    return datetime.now(UTC)
