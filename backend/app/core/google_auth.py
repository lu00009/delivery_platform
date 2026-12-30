"""Google ID token verification, selected by ``GOOGLE_AUTH_PROVIDER``.

- ``GoogleIdTokenVerifier`` (``GOOGLE_AUTH_PROVIDER=google``): checks the
  token with google-auth against Google's public keys: RS256 signature,
  ``exp``/``iat``, ``aud`` (one of ``GOOGLE_CLIENT_IDS``), ``iss``
  (``accounts.google.com``) and ``email_verified``. Only claims from a verified
  token are used. The caller gets ``GOOGLE_TOKEN_INVALID`` whatever failed; the
  reason is only in the log (``google_token_rejected``).
- ``FakeGoogleTokenVerifier`` (``GOOGLE_AUTH_PROVIDER=fake``): accepts
  ``fake-google:<sub>[:<email>]`` so dev builds can sign in without Google.
  Settings refuse it unless ``ENV=dev``.

Google's keys are fetched by ``HttpGoogleCerts``: 10 s timeout, retried with
backoff (a GET is idempotent), cached for the response's ``max-age`` and
fetched again early when a token names a key id the cache does not hold
(Google rotates its keys).
"""

import asyncio
import re
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated, Any, Protocol

import httpx
import jwt as pyjwt
import structlog
from fastapi import Depends
from google.auth import exceptions as google_exceptions
from google.auth import jwt as google_jwt

from app.core.config import GoogleAuthProvider, Settings, get_settings
from app.core.errors import ExternalServiceError, Unauthorized

GOOGLE_CERTS_URL = "https://www.googleapis.com/oauth2/v1/certs"
GOOGLE_ISSUERS = frozenset({"accounts.google.com", "https://accounts.google.com"})
GOOGLE_TIMEOUT_SECONDS = 10.0
GOOGLE_CERTS_ATTEMPTS = 3
GOOGLE_CERTS_BACKOFF_SECONDS = 0.5
# Used when Google's response has no usable Cache-Control max-age.
DEFAULT_CERTS_MAX_AGE_SECONDS = 3600
CLOCK_SKEW_SECONDS = 10

FAKE_TOKEN_PREFIX = "fake-google:"  # noqa: S105 (a prefix, not a secret)

_MAX_AGE = re.compile(r"max-age=(\d+)")

logger = structlog.get_logger(__name__)


class InvalidGoogleToken(Unauthorized):
    default_code = "GOOGLE_TOKEN_INVALID"
    default_message = "The Google sign-in is invalid or has expired. Try again."


@dataclass(frozen=True)
class GoogleIdentity:
    """Claims taken from a verified ID token."""

    subject: str
    email: str | None
    email_verified: bool
    name: str | None


class GoogleTokenVerifier(Protocol):
    async def verify(self, id_token: str) -> GoogleIdentity:
        """Return the token's identity. Raise ``InvalidGoogleToken`` if it is not valid."""
        ...


class GoogleCerts(Protocol):
    async def get(self, *, refresh: bool = False) -> Mapping[str, str]:
        """Google's public certificates (PEM) by key id. ``refresh`` skips the cache."""
        ...


# ---------------------------------------------------------------------------
# Real verifier


class HttpGoogleCerts:
    def __init__(
        self,
        url: str = GOOGLE_CERTS_URL,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        backoff_seconds: float = GOOGLE_CERTS_BACKOFF_SECONDS,
    ) -> None:
        self._url = url
        self._transport = transport
        self._backoff_seconds = backoff_seconds
        self._certs: Mapping[str, str] = {}
        self._expires_at = 0.0
        self._lock = asyncio.Lock()

    async def get(self, *, refresh: bool = False) -> Mapping[str, str]:
        if not refresh and time.monotonic() < self._expires_at:
            return self._certs
        async with self._lock:  # one fetch at a time; waiters reuse its result
            if not refresh and time.monotonic() < self._expires_at:
                return self._certs
            certs, max_age = await self._fetch()
            self._certs = certs
            self._expires_at = time.monotonic() + max_age
            return certs

    async def _fetch(self) -> tuple[dict[str, str], int]:
        async with httpx.AsyncClient(
            transport=self._transport, timeout=GOOGLE_TIMEOUT_SECONDS
        ) as client:
            for attempt in range(1, GOOGLE_CERTS_ATTEMPTS + 1):
                try:
                    response = await client.get(self._url)
                    response.raise_for_status()
                    certs = response.json()
                    if not isinstance(certs, dict) or not all(
                        isinstance(v, str) for v in certs.values()
                    ):
                        raise ValueError("unexpected certificate response")
                    return certs, _max_age(response.headers.get("cache-control", ""))
                except (httpx.HTTPError, ValueError) as exc:
                    logger.warning("google_certs_fetch_failed", attempt=attempt, error=str(exc))
                    if attempt == GOOGLE_CERTS_ATTEMPTS:
                        raise ExternalServiceError("Google sign-in is unavailable.") from exc
                    await asyncio.sleep(self._backoff_seconds * 2 ** (attempt - 1))
        raise AssertionError("unreachable")  # pragma: no cover


def _max_age(cache_control: str) -> int:
    match = _MAX_AGE.search(cache_control)
    return int(match.group(1)) if match else DEFAULT_CERTS_MAX_AGE_SECONDS


class GoogleIdTokenVerifier:
    def __init__(self, client_ids: Sequence[str], certs: GoogleCerts) -> None:
        if not client_ids:
            raise ValueError("at least one Google client id is required")
        self._client_ids = list(client_ids)
        self._certs = certs

    async def verify(self, id_token: str) -> GoogleIdentity:
        try:
            key_id = pyjwt.get_unverified_header(id_token).get("kid")
        except pyjwt.InvalidTokenError as exc:
            raise _reject("malformed") from exc
        certs = await self._certs.get()
        if key_id is not None and key_id not in certs:
            certs = await self._certs.get(refresh=True)  # Google may have rotated its keys

        try:
            # google-auth's jwt module is not annotated.
            claims: Mapping[str, Any] = google_jwt.decode(  # type: ignore[no-untyped-call]
                id_token,
                certs=certs,
                audience=self._client_ids,
                clock_skew_in_seconds=CLOCK_SKEW_SECONDS,
            )
        except (google_exceptions.GoogleAuthError, ValueError, KeyError, TypeError) as exc:
            # The message names the failed check (expired, wrong audience, ...)
            # and never contains the token.
            raise _reject(str(exc)) from exc

        if claims.get("iss") not in GOOGLE_ISSUERS:
            raise _reject("wrong issuer")
        identity = _identity_from_claims(claims)
        if not identity.email_verified:
            raise _reject("email not verified")
        return identity


def _reject(reason: str) -> InvalidGoogleToken:
    logger.info("google_token_rejected", reason=reason)
    return InvalidGoogleToken()


def _identity_from_claims(claims: Mapping[str, Any]) -> GoogleIdentity:
    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject:
        raise _reject("missing sub")
    email = claims.get("email")
    name = claims.get("name")
    return GoogleIdentity(
        subject=subject,
        email=email if isinstance(email, str) else None,
        # Google sends a boolean; very old tokens sent the string "true".
        email_verified=claims.get("email_verified") in (True, "true"),
        name=name if isinstance(name, str) and name.strip() else None,
    )


# ---------------------------------------------------------------------------
# Fake verifier (dev only)


class FakeGoogleTokenVerifier:
    """Accepts ``fake-google:<sub>`` or ``fake-google:<sub>:<email>``. Never verifies anything."""

    async def verify(self, id_token: str) -> GoogleIdentity:
        if not id_token.startswith(FAKE_TOKEN_PREFIX):
            raise InvalidGoogleToken()
        subject, _, email = id_token.removeprefix(FAKE_TOKEN_PREFIX).partition(":")
        if not subject:
            raise InvalidGoogleToken()
        logger.warning("google_fake_token_accepted")
        return GoogleIdentity(
            subject=subject, email=email or None, email_verified=bool(email), name=None
        )


@lru_cache
def _verifier_for(provider: GoogleAuthProvider, client_ids: tuple[str, ...]) -> GoogleTokenVerifier:
    if provider == "fake":
        return FakeGoogleTokenVerifier()
    return GoogleIdTokenVerifier(client_ids, HttpGoogleCerts())


def get_google_verifier(
    settings: Annotated[Settings, Depends(get_settings)],
) -> GoogleTokenVerifier:
    return _verifier_for(settings.google_auth_provider, tuple(settings.google_client_ids))


GoogleVerifierDep = Annotated[GoogleTokenVerifier, Depends(get_google_verifier)]
