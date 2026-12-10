from collections.abc import AsyncIterator, Callable
from typing import Any

import pytest
from fastapi import FastAPI
from redis.asyncio import Redis

from app.core.config import Settings, get_settings
from app.core.sms import InMemorySmsAdapter, get_sms_adapter


@pytest.fixture(autouse=True)
async def _clean_redis(redis: Redis) -> AsyncIterator[None]:
    yield


@pytest.fixture(autouse=True)
def sms(app: FastAPI) -> InMemorySmsAdapter:
    """Every auth test sends SMS into this in-memory outbox."""
    adapter = InMemorySmsAdapter()
    app.dependency_overrides[get_sms_adapter] = lambda: adapter
    return adapter


@pytest.fixture
def use_settings(app: FastAPI, settings: Settings) -> Callable[..., Settings]:
    """``use_settings(env="prod")``: serve the app's requests with changed settings."""

    def apply(**changes: Any) -> Settings:
        changed = settings.model_copy(update=changes)
        app.dependency_overrides[get_settings] = lambda: changed
        return changed

    return apply


@pytest.fixture(autouse=True)
def _dev_settings(use_settings: Callable[..., Settings]) -> None:
    # Tests do not depend on the ENV of the machine that runs them.
    use_settings(env="dev")
