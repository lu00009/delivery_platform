from collections.abc import AsyncIterator, Callable
from typing import Any

import pytest
from fastapi import APIRouter, FastAPI
from pydantic import BaseModel
from redis.asyncio import Redis

from app.core.config import Settings, get_settings
from app.core.google_auth import GoogleIdTokenVerifier, get_google_verifier
from app.core.sms import InMemorySmsAdapter, get_sms_adapter
from app.modules.auth.dependencies import PhoneVerifiedUser
from tests.modules.auth.google_tokens import (
    CLIENT_IDS,
    KEY_ID,
    SIGNING_KEY,
    StaticCerts,
    public_pem,
)

CHECKOUT_URL = "/api/v1/_test/orders/checkout"


class CheckoutOut(BaseModel):
    user_id: str


# Stand-in for the real checkout (and courier / merchant submit) endpoints,
# which guard themselves with the same PhoneVerifiedUser dependency.
_guarded_router = APIRouter(prefix="/api/v1/_test/orders")


@_guarded_router.post("/checkout", response_model=CheckoutOut)
async def checkout(user: PhoneVerifiedUser) -> CheckoutOut:
    return CheckoutOut(user_id=str(user.id))


@pytest.fixture(autouse=True)
def _guarded_routes(app: FastAPI) -> None:
    app.include_router(_guarded_router)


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
def google_certs() -> StaticCerts:
    return StaticCerts({KEY_ID: public_pem(SIGNING_KEY)})


@pytest.fixture(autouse=True)
def google_verifier(app: FastAPI, google_certs: StaticCerts) -> GoogleIdTokenVerifier:
    """The real verifier, with Google's public keys replaced by a local test key."""
    verifier = GoogleIdTokenVerifier(CLIENT_IDS, google_certs)
    app.dependency_overrides[get_google_verifier] = lambda: verifier
    return verifier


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
