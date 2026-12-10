import json

import httpx
import pytest

from app.core.errors import ExternalServiceError
from app.core.google_auth import (
    DEFAULT_CERTS_MAX_AGE_SECONDS,
    GOOGLE_TIMEOUT_SECONDS,
    FakeGoogleTokenVerifier,
    GoogleIdTokenVerifier,
    HttpGoogleCerts,
    InvalidGoogleToken,
    _max_age,
    _verifier_for,
)

CERTS = {"key-1": "-----BEGIN PUBLIC KEY-----\n...\n-----END PUBLIC KEY-----\n"}


class FakeGoogle:
    """httpx transport that answers with queued responses and records requests."""

    def __init__(self, *responses: httpx.Response) -> None:
        self.responses = list(responses)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.responses.pop(0)


def ok(max_age: int | None = 3600, body: object = CERTS) -> httpx.Response:
    headers = {"cache-control": f"public, max-age={max_age}"} if max_age is not None else {}
    return httpx.Response(200, content=json.dumps(body), headers=headers)


def certs_with(google: FakeGoogle) -> HttpGoogleCerts:
    return HttpGoogleCerts(transport=httpx.MockTransport(google), backoff_seconds=0)


async def test_certs_are_cached_for_max_age() -> None:
    google = FakeGoogle(ok(), ok())
    certs = certs_with(google)

    assert await certs.get() == CERTS
    assert await certs.get() == CERTS
    assert len(google.requests) == 1
    assert google.requests[0].extensions["timeout"]["read"] == GOOGLE_TIMEOUT_SECONDS

    assert await certs.get(refresh=True) == CERTS
    assert len(google.requests) == 2


async def test_certs_expire_with_max_age_zero() -> None:
    google = FakeGoogle(ok(max_age=0), ok(max_age=0))
    certs = certs_with(google)

    await certs.get()
    await certs.get()

    assert len(google.requests) == 2


def test_default_max_age_without_cache_control() -> None:
    assert _max_age("") == DEFAULT_CERTS_MAX_AGE_SECONDS
    assert _max_age("public, max-age=19800, must-revalidate") == 19800


async def test_certs_fetch_is_retried() -> None:
    google = FakeGoogle(httpx.Response(503), ok())

    assert await certs_with(google).get() == CERTS
    assert len(google.requests) == 2


async def test_certs_fetch_gives_up_after_three_attempts() -> None:
    google = FakeGoogle(httpx.Response(500), ok(body=["not", "a", "map"]), httpx.Response(502))

    with pytest.raises(ExternalServiceError):
        await certs_with(google).get()
    assert len(google.requests) == 3


def test_verifier_needs_client_ids() -> None:
    with pytest.raises(ValueError, match="client id"):
        GoogleIdTokenVerifier([], certs_with(FakeGoogle()))


async def test_fake_verifier_accepts_dev_tokens() -> None:
    verifier = FakeGoogleTokenVerifier()

    identity = await verifier.verify("fake-google:123:dev@example.com")
    bare = await verifier.verify("fake-google:456")

    assert (identity.subject, identity.email, identity.email_verified) == (
        "123",
        "dev@example.com",
        True,
    )
    assert (bare.subject, bare.email, bare.email_verified) == ("456", None, False)


@pytest.mark.parametrize("token", ["fake-google:", "eyJhbGciOi.real.token", ""])
async def test_fake_verifier_rejects_other_tokens(token: str) -> None:
    with pytest.raises(InvalidGoogleToken):
        await FakeGoogleTokenVerifier().verify(token)


def test_provider_selects_verifier() -> None:
    assert isinstance(_verifier_for("fake", ()), FakeGoogleTokenVerifier)
    assert isinstance(_verifier_for("google", ("web.apps",)), GoogleIdTokenVerifier)
