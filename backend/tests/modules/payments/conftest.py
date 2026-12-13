from collections.abc import Callable
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from pydantic import SecretStr
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.db.ids import uuid7
from app.modules.payments import queue
from app.modules.payments.models import Payment
from app.modules.payments.providers import ChapaProvider, FakeProvider
from app.modules.payments.router import get_payment_provider
from app.modules.users.models import User
from tests.modules.orders.helpers import Parties, insert_parties
from tests.modules.payments.helpers import (
    CHAPA_BASE,
    INITIATE_URL,
    WEBHOOK_SECRET,
    Checkout,
    insert_checkout,
    payment_of,
)

Headers = Callable[[User], dict[str, str]]


@pytest.fixture
def payment_settings(settings: Settings) -> Settings:
    return settings.model_copy(
        update={
            "chapa_webhook_secret": SecretStr(WEBHOOK_SECRET),
            "payment_return_url": "https://app.test/payments/return",
            "payment_callback_url": "https://api.test/api/v1/payments/callbacks/chapa",
            "public_api_base_url": "http://api.test",
        }
    )


@pytest.fixture
def fake(redis: Redis) -> FakeProvider:
    """The fake provider; ``redis`` empties the test Redis database around the test."""
    return FakeProvider(redis, "http://api.test")


@pytest.fixture
def chapa() -> ChapaProvider:
    return ChapaProvider(
        base_url=CHAPA_BASE,
        secret_key="CHASECK_TEST-not-a-real-key",
        return_url="https://app.test/payments/return",
        callback_url="https://api.test/api/v1/payments/callbacks/chapa",
        verify_backoff_seconds=0,
    )


@pytest.fixture(autouse=True)
def wire_app(app: FastAPI, payment_settings: Settings, fake: FakeProvider) -> None:
    """Requests get the fake provider and settings with a webhook secret, unless a test swaps."""
    app.dependency_overrides[get_settings] = lambda: payment_settings
    app.dependency_overrides[get_payment_provider] = lambda: fake


@pytest.fixture
def use_chapa(app: FastAPI, chapa: ChapaProvider) -> ChapaProvider:
    app.dependency_overrides[get_payment_provider] = lambda: chapa
    return chapa


@pytest.fixture(autouse=True)
def queued(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, tuple[Any, ...]]]:
    """Celery tasks requested after a commit, recorded instead of sent."""
    sent: list[tuple[str, tuple[Any, ...]]] = []
    monkeypatch.setattr(queue, "send", lambda name, args, countdown=None: sent.append((name, args)))
    return sent


@pytest.fixture
async def parties(db_session: AsyncSession) -> Parties:
    return await insert_parties(db_session)


@pytest.fixture
def headers(parties: Parties, auth_headers: Headers) -> dict[str, str]:
    return auth_headers(parties.customer)


@pytest.fixture
async def checkout(db_session: AsyncSession, parties: Parties) -> Checkout:
    return await insert_checkout(db_session, parties.customer, parties.merchant)


@pytest.fixture
async def payment(
    client: AsyncClient, db_session: AsyncSession, checkout: Checkout, headers: dict[str, str]
) -> Payment:
    """The checkout's payment, initiated through the API with the fake provider."""
    response = await client.post(
        INITIATE_URL,
        json={"checkout_group_id": str(checkout.group.id)},
        headers={**headers, "Idempotency-Key": uuid7().hex},
    )
    assert response.status_code == 200, response.text
    return await payment_of(db_session, checkout)
