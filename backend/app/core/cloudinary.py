"""Cloudinary object storage (``STORAGE_PROVIDER=cloudinary``).

For hosts without S3-compatible storage (the Render test server). Every file
is a Cloudinary *raw* asset whose public ID is the object key (with
``CLOUDINARY_URL``'s folder in front, if any), so it is served byte for byte
under its own name:

- ``public`` bucket: delivery type ``upload``, world readable at
  ``https://res.cloudinary.com/<cloud>/raw/upload/<key>``.
- ``private`` bucket: delivery type ``authenticated``, readable only through a
  signed URL. Cloudinary's free plan has no expiring delivery URLs, so the
  signed URL ``presign_get`` returns does not expire; it cannot be guessed
  or changed to reach another file.

Cloudinary does not accept a presigned PUT, which every client already uses.
So ``presign_put`` returns a *relay* URL on this API
(``PUT /api/v1/uploads/relay/<token>``). The token is an HMAC-signed ticket
naming the bucket, key, content type, exact size and expiry; the relay
endpoint checks it and uploads the body to Cloudinary. Clients send the same
PUT as before, to a different host.

The content type is kept in the asset's context (``content_type=...``) so
``head`` can report it. Calls to Cloudinary time out after 10 s. Uploads
overwrite the same public ID and deletes of a missing asset succeed, so all
calls are idempotent and are retried (3 attempts, with backoff) on network
errors and 5xx answers. Failures raise ``ExternalServiceError``.
"""

import asyncio
import base64
import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, unquote, urlsplit

import httpx
import structlog

from app.core.errors import ExternalServiceError
from app.core.storage import Bucket, StoredObject

CLOUDINARY_TIMEOUT_SECONDS = 10
CLOUDINARY_MAX_ATTEMPTS = 3
RELAY_PATH = "/api/v1/uploads/relay"
API_BASE = "https://api.cloudinary.com/v1_1"
DELIVERY_BASE = "https://res.cloudinary.com"

_DELIVERY_TYPES: dict[Bucket, str] = {"public": "upload", "private": "authenticated"}

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class CloudinaryCredentials:
    cloud_name: str
    api_key: str
    api_secret: str
    folder: str = ""


def parse_cloudinary_url(url: str) -> CloudinaryCredentials:
    """Parse ``cloudinary://<api_key>:<api_secret>@<cloud_name>[/<folder>]``.

    That is the dashboard's "API environment variable" value.
    """
    parts = urlsplit(url.strip())
    if (
        parts.scheme != "cloudinary"
        or not parts.username
        or not parts.password
        or not parts.hostname
    ):
        raise ValueError(
            "CLOUDINARY_URL must look like cloudinary://<api_key>:<api_secret>@<cloud_name>"
        )
    return CloudinaryCredentials(
        cloud_name=parts.hostname,
        api_key=unquote(parts.username),
        api_secret=unquote(parts.password),
        folder=parts.path.strip("/"),
    )


@dataclass(frozen=True)
class RelayTicket:
    bucket: Bucket
    key: str
    content_type: str
    size: int
    expires_at: int


class InvalidRelayToken(Exception):
    """The relay token is malformed, tampered with or expired."""


class CloudinaryStorage:
    def __init__(
        self,
        credentials: CloudinaryCredentials,
        *,
        relay_base_url: str,
        transport: httpx.AsyncBaseTransport | None = None,
        retry_sleep: float = 0.5,
    ) -> None:
        self._c = credentials
        self._relay_base_url = relay_base_url.rstrip("/")
        self._transport = transport
        self._retry_sleep = retry_sleep
        # Separate from the API secret itself, so a relay token never doubles as
        # a Cloudinary signature.
        self._relay_key = hashlib.sha256(
            b"upload-relay:" + credentials.api_secret.encode()
        ).digest()

    # -- names and URLs (no network) ------------------------------------------

    def _public_id(self, key: str) -> str:
        return f"{self._c.folder}/{key}" if self._c.folder else key

    def presign_put(
        self, bucket: Bucket, key: str, *, content_type: str, size: int, expires_in: int
    ) -> str:
        ticket = {
            "b": bucket,
            "k": key,
            "ct": content_type,
            "sz": size,
            "exp": int(time.time()) + expires_in,
        }
        payload = _b64(json.dumps(ticket, separators=(",", ":"), sort_keys=True).encode())
        signature = _b64(hmac.new(self._relay_key, payload.encode(), hashlib.sha256).digest())
        return f"{self._relay_base_url}{RELAY_PATH}/{payload}.{signature}"

    def read_relay_token(self, token: str) -> RelayTicket:
        payload, _, signature = token.partition(".")
        expected = _b64(hmac.new(self._relay_key, payload.encode(), hashlib.sha256).digest())
        if not payload or not hmac.compare_digest(signature, expected):
            raise InvalidRelayToken()
        try:
            data = json.loads(_unb64(payload))
            ticket = RelayTicket(
                bucket=data["b"],
                key=str(data["k"]),
                content_type=str(data["ct"]),
                size=int(data["sz"]),
                expires_at=int(data["exp"]),
            )
        except (ValueError, KeyError, TypeError) as exc:
            raise InvalidRelayToken() from exc
        if ticket.bucket not in _DELIVERY_TYPES or ticket.expires_at < time.time():
            raise InvalidRelayToken()
        return ticket

    def presign_get(self, bucket: Bucket, key: str, *, expires_in: int) -> str:
        if bucket == "public":
            return self.public_url(key)
        public_id = self._public_id(key)
        # SHA-1 is what Cloudinary's signature scheme requires; not a choice made here.
        # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1
        digest = hashlib.sha1((public_id + self._c.api_secret).encode()).digest()  # noqa: S324 - Cloudinary's URL signature
        signature = base64.urlsafe_b64encode(digest).decode()[:8]
        return (
            f"{DELIVERY_BASE}/{self._c.cloud_name}/raw/authenticated/"
            f"s--{signature}--/{quote(public_id)}"
        )

    def public_url(self, key: str) -> str:
        return f"{DELIVERY_BASE}/{self._c.cloud_name}/raw/upload/{quote(self._public_id(key))}"

    # -- calls to Cloudinary ---------------------------------------------------

    async def head(self, bucket: Bucket, key: str) -> StoredObject | None:
        url = (
            f"{API_BASE}/{self._c.cloud_name}/resources/raw/{_DELIVERY_TYPES[bucket]}/"
            f"{quote(self._public_id(key))}"
        )
        response = await self._request("head", "GET", url, params={"context": "true"}, auth=True)
        if response.status_code == httpx.codes.NOT_FOUND:
            return None
        body = self._json(response, "head")
        custom = (body.get("context") or {}).get("custom") or {}
        return StoredObject(size=int(body["bytes"]), content_type=custom.get("content_type"))

    async def put_object(
        self,
        bucket: Bucket,
        key: str,
        body: bytes,
        *,
        content_type: str,
        content_disposition: str | None = None,
    ) -> None:
        # Raw assets are served under their own name; Content-Disposition cannot be set.
        params = self._signed(
            {
                "public_id": self._public_id(key),
                "type": _DELIVERY_TYPES[bucket],
                "overwrite": "true",
                "invalidate": "true",
                "context": f"content_type={_escape_context(content_type)}",
            }
        )
        url = f"{API_BASE}/{self._c.cloud_name}/raw/upload"
        response = await self._request(
            "put", "POST", url, data=params, files={"file": (key.rsplit("/", 1)[-1], body)}
        )
        self._json(response, "put")

    async def delete(self, bucket: Bucket, key: str) -> None:
        params = self._signed(
            {
                "public_id": self._public_id(key),
                "type": _DELIVERY_TYPES[bucket],
                "invalidate": "true",
            }
        )
        url = f"{API_BASE}/{self._c.cloud_name}/raw/destroy"
        response = await self._request("delete", "POST", url, data=params)
        # {"result": "ok"} or {"result": "not found"}: both mean it is gone.
        self._json(response, "delete")

    def _signed(self, params: dict[str, str]) -> dict[str, str]:
        params = {**params, "timestamp": str(int(time.time()))}
        to_sign = "&".join(f"{k}={params[k]}" for k in sorted(params))
        # SHA-1 is what Cloudinary's signature scheme requires; not a choice made here.
        # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1
        signature = hashlib.sha1((to_sign + self._c.api_secret).encode()).hexdigest()  # noqa: S324 - Cloudinary's API signature
        return {**params, "api_key": self._c.api_key, "signature": signature}

    async def _request(
        self,
        operation: str,
        method: str,
        url: str,
        *,
        auth: bool = False,
        **kwargs: Any,
    ) -> httpx.Response:
        basic = httpx.BasicAuth(self._c.api_key, self._c.api_secret) if auth else None
        async with httpx.AsyncClient(
            timeout=CLOUDINARY_TIMEOUT_SECONDS, transport=self._transport, auth=basic
        ) as client:
            for attempt in range(1, CLOUDINARY_MAX_ATTEMPTS + 1):
                try:
                    response = await client.request(method, url, **kwargs)
                except httpx.HTTPError as exc:
                    if attempt == CLOUDINARY_MAX_ATTEMPTS:
                        raise _storage_error(operation, type(exc).__name__) from exc
                else:
                    if response.status_code < httpx.codes.INTERNAL_SERVER_ERROR:
                        return response
                    if attempt == CLOUDINARY_MAX_ATTEMPTS:
                        raise _storage_error(operation, f"HTTP {response.status_code}")
                await asyncio.sleep(self._retry_sleep * 2 ** (attempt - 1))
        raise AssertionError("unreachable")  # pragma: no cover

    @staticmethod
    def _json(response: httpx.Response, operation: str) -> dict[str, Any]:
        if response.is_success:
            try:
                body = response.json()
            except ValueError:
                body = None
            if isinstance(body, dict):
                return body
        raise _storage_error(operation, f"HTTP {response.status_code}")


def _storage_error(operation: str, error: str) -> ExternalServiceError:
    # Only the operation and status: never the URL (it holds a signature) or keys.
    logger.warning("storage_call_failed", provider="cloudinary", operation=operation, error=error)
    return ExternalServiceError("File storage is unavailable. Try again later.")


def _escape_context(value: str) -> str:
    # Cloudinary context values escape "=" and "|" with a backslash.
    return value.replace("\\", "\\\\").replace("=", "\\=").replace("|", "\\|")


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
