import pytest
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.payments.providers import FakeProvider
from tests.modules.orders.helpers import Parties, insert_parties


@pytest.fixture
async def parties(db_session: AsyncSession) -> Parties:
    return await insert_parties(db_session)


@pytest.fixture
def provider(redis: Redis) -> FakeProvider:
    """Refunds through it are ``processed`` at once."""
    return FakeProvider(redis, "http://test")
