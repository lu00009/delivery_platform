"""Push notification adapter interface and implementations, selected by ``PUSH_PROVIDER``.

- ``FcmPushAdapter`` (``PUSH_PROVIDER=fcm``): Firebase Cloud Messaging HTTP v1,
  authorised with the service account in ``FCM_SERVICE_ACCOUNT_JSON``.
- ``FakePushAdapter`` (``PUSH_PROVIDER=fake``, dev and staging, never prod): logs each push and
  keeps it in a list; tests read that list and choose tokens to report as
  unregistered.

``send`` delivers one message to one device token and reports whether it was
sent, failed, or the token is dead (``UNREGISTERED``: the app was uninstalled
or the token expired), in which case the caller deletes the token. Sending is
not idempotent (a retry can show the notification twice), so sends are never
retried; fetching the OAuth access token is, and is retried with backoff.
Every HTTP call times out after 10 s. Tokens are never logged.
"""

import asyncio
import json
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Final, Protocol

import httpx
import structlog
from google.auth import crypt
from google.auth import jwt as google_jwt

from app.core.config import Settings

logger = structlog.get_logger(__name__)

PUSH_TIMEOUT_SECONDS: Final = 10.0
FCM_SCOPE: Final = "https://www.googleapis.com/auth/firebase.messaging"
FCM_SEND_URL: Final = "https://fcm.googleapis.com/v1/projects/{project_id}/messages:send"
DEFAULT_TOKEN_URI: Final = "https://oauth2.googleapis.com/token"  # noqa: S105 (a URL)
# Access tokens live an hour; a new one is fetched this long before expiry.
_TOKEN_REFRESH_MARGIN_SECONDS: Final = 300
_ASSERTION_LIFETIME_SECONDS: Final = 3600
_TOKEN_ATTEMPTS: Final = 3
_TOKEN_BACKOFF_SECONDS: Final = 0.5
REQUIRED_SERVICE_ACCOUNT_KEYS: Final = ("project_id", "client_email", "private_key")


class PushOutcome(StrEnum):
    SENT = "sent"
    # The token is dead; delete it.
    UNREGISTERED = "unregistered"
    FAILED = "failed"


@dataclass(frozen=True)
class PushMessage:
    """One push to one device.

    ``data`` reaches the app in every case. A ``data_only`` message has no
    title or body shown by the system: the app handles it (the courier's
    offer screen). ``high_priority`` wakes the device at once.

    An ``android_alarm`` message is data only on Android, at high priority,
    so the app raises its own alarm (the merchant app's looping new-order
    sound and full-screen screen); on iOS it is a normal alert with sound.
    """

    token: str
    title: str
    body: str
    data: Mapping[str, str]
    high_priority: bool = False
    data_only: bool = False
    android_alarm: bool = False


class PushAdapter(Protocol):
    async def send(self, message: PushMessage) -> PushOutcome:
        """Send ``message``; never raises for a delivery failure."""
        ...


# ---------------------------------------------------------------------------
# FCM HTTP v1


def parse_service_account(raw: str) -> dict[str, Any]:
    """The service account key as a dict; ValueError if it is not one."""
    try:
        info = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("FCM_SERVICE_ACCOUNT_JSON is not valid JSON") from exc
    if not isinstance(info, dict):
        raise ValueError("FCM_SERVICE_ACCOUNT_JSON must be a JSON object")
    missing = [key for key in REQUIRED_SERVICE_ACCOUNT_KEYS if not info.get(key)]
    if missing:
        raise ValueError(f"FCM_SERVICE_ACCOUNT_JSON lacks {', '.join(missing)}")
    return info


def fcm_message_body(message: PushMessage) -> dict[str, Any]:
    """The ``messages:send`` request body for ``message``."""
    body: dict[str, Any] = {"token": message.token, "data": dict(message.data)}
    if message.android_alarm:
        # No top-level notification: Android hands the data to the app, which
        # shows the alarm itself. iOS cannot, so it gets the alert in apns.
        body["apns"] = {
            "headers": {"apns-push-type": "alert", "apns-priority": "10"},
            "payload": {
                "aps": {"alert": {"title": message.title, "body": message.body}, "sound": "default"}
            },
        }
        body["android"] = {"priority": "high"}
        return {"message": body}
    if message.data_only:
        # iOS only delivers silent (background) pushes at priority 5.
        body["apns"] = {
            "headers": {"apns-push-type": "background", "apns-priority": "5"},
            "payload": {"aps": {"content-available": 1}},
        }
    else:
        body["notification"] = {"title": message.title, "body": message.body}
        body["apns"] = {"headers": {"apns-priority": "10" if message.high_priority else "5"}}
    body["android"] = {"priority": "high" if message.high_priority else "normal"}
    return {"message": body}


def _is_unregistered(response: httpx.Response) -> bool:
    try:
        error = response.json().get("error", {})
    except ValueError:
        return False
    details = error.get("details") or []
    return any(
        isinstance(detail, dict) and detail.get("errorCode") == "UNREGISTERED" for detail in details
    )


@dataclass
class _CachedToken:
    value: str
    expires_at: float


# Access tokens by service account e-mail. Kept across adapters: Celery tasks
# build a new adapter (and event loop) per run, and a token is valid for an hour.
_token_cache: dict[str, _CachedToken] = {}


class FcmPushAdapter:
    def __init__(
        self,
        service_account: Mapping[str, Any],
        *,
        http: httpx.AsyncClient | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._account = dict(service_account)
        self._project_id: str = self._account["project_id"]
        self._client_email: str = self._account["client_email"]
        self._token_uri: str = self._account.get("token_uri") or DEFAULT_TOKEN_URI
        self._signer = crypt.RSASigner.from_service_account_info(self._account)  # type: ignore[no-untyped-call]
        self._http = http or httpx.AsyncClient(timeout=PUSH_TIMEOUT_SECONDS)
        self._clock = clock
        self._lock = asyncio.Lock()

    async def aclose(self) -> None:
        await self._http.aclose()

    def _assertion(self) -> str:
        now = int(self._clock())
        payload = {
            "iss": self._client_email,
            "scope": FCM_SCOPE,
            "aud": self._token_uri,
            "iat": now,
            "exp": now + _ASSERTION_LIFETIME_SECONDS,
        }
        encoded: bytes = google_jwt.encode(self._signer, payload)  # type: ignore[no-untyped-call]
        return encoded.decode()

    async def _fetch_token(self) -> _CachedToken:
        """POST the signed assertion to Google; retried with backoff, since it changes nothing.

        A 4xx (bad or revoked key) is not retried.
        """
        last_error: Exception | None = None
        for attempt in range(_TOKEN_ATTEMPTS):
            if attempt:
                await asyncio.sleep(_TOKEN_BACKOFF_SECONDS * 2 ** (attempt - 1))
            try:
                response = await self._http.post(
                    self._token_uri,
                    data={
                        "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                        "assertion": self._assertion(),
                    },
                )
            except httpx.TransportError as exc:
                last_error = exc
                continue
            if response.status_code >= 500:
                last_error = RuntimeError(f"token endpoint answered {response.status_code}")
                continue
            response.raise_for_status()
            body = response.json()
            return _CachedToken(
                value=str(body["access_token"]),
                expires_at=self._clock() + float(body.get("expires_in", 3600)),
            )
        raise RuntimeError("FCM token endpoint kept failing") from last_error

    async def _access_token(self) -> str:
        async with self._lock:
            cached = _token_cache.get(self._client_email)
            if cached is None or cached.expires_at - _TOKEN_REFRESH_MARGIN_SECONDS <= self._clock():
                cached = await self._fetch_token()
                _token_cache[self._client_email] = cached
            return cached.value

    async def send(self, message: PushMessage) -> PushOutcome:
        try:
            token = await self._access_token()
        except Exception:
            logger.warning("push.fcm_auth_failed", exc_info=True)
            return PushOutcome.FAILED
        try:
            response = await self._http.post(
                FCM_SEND_URL.format(project_id=self._project_id),
                json=fcm_message_body(message),
                headers={"Authorization": f"Bearer {token}"},
            )
        except httpx.TransportError as exc:
            logger.warning("push.fcm_unreachable", error=type(exc).__name__)
            return PushOutcome.FAILED
        if response.is_success:
            return PushOutcome.SENT
        if _is_unregistered(response):
            return PushOutcome.UNREGISTERED
        if response.status_code == 401:
            # Revoked or rotated key: fetch a new access token next time.
            _token_cache.pop(self._client_email, None)
        logger.warning("push.fcm_rejected", status=response.status_code)
        return PushOutcome.FAILED


# ---------------------------------------------------------------------------
# Fake


@dataclass
class FakePushAdapter:
    """Records pushes instead of sending them. Tokens in ``unregistered`` report dead."""

    sent: list[PushMessage] = field(default_factory=list)
    unregistered: set[str] = field(default_factory=set)

    async def send(self, message: PushMessage) -> PushOutcome:
        if message.token in self.unregistered:
            return PushOutcome.UNREGISTERED
        self.sent.append(message)
        logger.info(
            "push_fake",
            title=message.title,
            data=dict(message.data),
            high_priority=message.high_priority,
            data_only=message.data_only,
            android_alarm=message.android_alarm,
        )
        return PushOutcome.SENT


def build_push_adapter(settings: Settings) -> PushAdapter:
    """A new adapter for ``settings.push_provider``.

    One per event loop: the FCM adapter holds an HTTP client.
    """
    if settings.push_provider == "fcm":
        if settings.fcm_service_account_json is None:  # Settings refuses this; for mypy
            raise RuntimeError("FCM_SERVICE_ACCOUNT_JSON is not set")
        return FcmPushAdapter(
            parse_service_account(settings.fcm_service_account_json.get_secret_value())
        )
    return FakePushAdapter()


async def close_push_adapter(adapter: PushAdapter) -> None:
    if isinstance(adapter, FcmPushAdapter):
        await adapter.aclose()
