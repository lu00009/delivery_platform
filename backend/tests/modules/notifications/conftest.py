from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.push import FakePushAdapter
from tests.modules.orders.conftest import live  # noqa: F401  (the fixture, for real connections)
from tests.modules.orders.helpers import Parties, insert_parties


@pytest.fixture
async def parties(db_session: AsyncSession) -> Parties:
    return await insert_parties(db_session)


@pytest.fixture
def push() -> FakePushAdapter:
    return FakePushAdapter()


@pytest.fixture
def now() -> datetime:
    return datetime.now(UTC)
