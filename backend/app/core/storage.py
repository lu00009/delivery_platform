"""Object storage adapter: S3 (MinIO in dev), and an in-memory fake for tests.

``STORAGE_PROVIDER=cloudinary`` uses ``app.core.cloudinary`` instead.

Two buckets:

- ``public``: product images and merchant logos/covers. Objects are world
  readable at ``public_url(key)``.
- ``private``: merchant and courier documents. Objects are read only through
  short-lived presigned GET URLs.

Clients upload directly to storage with a presigned PUT URL; the API never
proxies file bytes. Presigning is a local computation (no network call).

``S3Storage`` calls storage only for ``head``, ``delete`` and ``put_object``
(server-generated files such as report exports, overwritten whole). All are
idempotent, so botocore retries them (standard mode, 3 attempts with
backoff). Connect and read timeouts are 10 s. Failures raise
``ExternalServiceError``.

URLs handed to clients (presigned and public) use ``S3_PUBLIC_ENDPOINT_URL``
when set, because the endpoint the API uses inside Docker (``http://minio:9000``)
is not reachable from a phone or browser. A SigV4 signature covers the host,
so presigning must happen with the public host, not by rewriting a URL.
"""

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Annotated, Literal, Protocol
from urllib.parse import quote

import boto3
import structlog
from botocore.client import Config as BotoConfig
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import Depends

from app.core.config import Settings, get_settings
from app.core.errors import ExternalServiceError

Bucket = Literal["public", "private"]

STORAGE_TIMEOUT_SECONDS = 10
STORAGE_MAX_ATTEMPTS = 3

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class StoredObject:
    size: int
    content_type: str | None


class Storage(Protocol):
    def presign_put(
        self, bucket: Bucket, key: str, *, content_type: str, size: int, expires_in: int
    ) -> str:
        """A URL the client PUTs the file to, with ``Content-Type: content_type``."""
        ...

    def presign_get(self, bucket: Bucket, key: str, *, expires_in: int) -> str:
        """A temporary download URL (for private documents)."""
        ...

    def public_url(self, key: str) -> str:
        """The permanent URL of an object in the public bucket."""
        ...

    async def head(self, bucket: Bucket, key: str) -> StoredObject | None:
        """The object's size and type, or None if it does not exist."""
        ...

    async def put_object(
        self,
        bucket: Bucket,
        key: str,
        body: bytes,
        *,
        content_type: str,
        content_disposition: str | None = None,
    ) -> None:
        """Upload ``body`` from the server (e.g. a generated report). Idempotent: overwrites."""
        ...

    async def delete(self, bucket: Bucket, key: str) -> None:
        """Delete the object. Deleting a missing object is not an error."""
        ...


# ---------------------------------------------------------------------------
# S3 / MinIO


class S3Storage:
    def __init__(
        self,
        *,
        region: str,
        access_key_id: str,
        secret_access_key: str,
        buckets: Mapping[Bucket, str],
        endpoint_url: str | None = None,
        public_endpoint_url: str | None = None,
    ) -> None:
        self._buckets = dict(buckets)
        self._region = region
        self._public_endpoint_url = public_endpoint_url or endpoint_url
        session = boto3.session.Session(
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name=region,
        )
        # API calls from the backend, on the internal endpoint.
        self._client = session.client(
            "s3", endpoint_url=endpoint_url, config=self._config(endpoint_url)
        )
        # Presigning only (no network), on the host clients will connect to.
        self._signer = session.client(
            "s3",
            endpoint_url=self._public_endpoint_url,
            config=self._config(self._public_endpoint_url),
        )

    @staticmethod
    def _config(endpoint_url: str | None) -> BotoConfig:
        return BotoConfig(
            signature_version="s3v4",
            connect_timeout=STORAGE_TIMEOUT_SECONDS,
            read_timeout=STORAGE_TIMEOUT_SECONDS,
            retries={"max_attempts": STORAGE_MAX_ATTEMPTS, "mode": "standard"},
            # MinIO (any custom endpoint) needs path-style URLs; AWS uses virtual hosts.
            s3={"addressing_style": "path" if endpoint_url else "auto"},
        )

    def presign_put(
        self, bucket: Bucket, key: str, *, content_type: str, size: int, expires_in: int
    ) -> str:
        url: str = self._signer.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": self._buckets[bucket],
                "Key": key,
                "ContentType": content_type,
                "ContentLength": size,
            },
            ExpiresIn=expires_in,
            HttpMethod="PUT",
        )
        return url

    def presign_get(self, bucket: Bucket, key: str, *, expires_in: int) -> str:
        url: str = self._signer.generate_presigned_url(
            "get_object",
            Params={"Bucket": self._buckets[bucket], "Key": key},
            ExpiresIn=expires_in,
            HttpMethod="GET",
        )
        return url

    def public_url(self, key: str) -> str:
        bucket = self._buckets["public"]
        if self._public_endpoint_url:
            return f"{self._public_endpoint_url.rstrip('/')}/{bucket}/{quote(key)}"
        return f"https://{bucket}.s3.{self._region}.amazonaws.com/{quote(key)}"

    async def head(self, bucket: Bucket, key: str) -> StoredObject | None:
        try:
            response = await asyncio.to_thread(
                self._client.head_object, Bucket=self._buckets[bucket], Key=key
            )
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                return None
            raise _storage_error("head", exc) from exc
        except BotoCoreError as exc:
            raise _storage_error("head", exc) from exc
        return StoredObject(
            size=int(response["ContentLength"]), content_type=response.get("ContentType")
        )

    async def put_object(
        self,
        bucket: Bucket,
        key: str,
        body: bytes,
        *,
        content_type: str,
        content_disposition: str | None = None,
    ) -> None:
        extra = {"ContentDisposition": content_disposition} if content_disposition else {}
        try:
            await asyncio.to_thread(
                self._client.put_object,
                Bucket=self._buckets[bucket],
                Key=key,
                Body=body,
                ContentType=content_type,
                **extra,
            )
        except (ClientError, BotoCoreError) as exc:
            raise _storage_error("put", exc) from exc

    async def delete(self, bucket: Bucket, key: str) -> None:
        try:
            await asyncio.to_thread(
                self._client.delete_object, Bucket=self._buckets[bucket], Key=key
            )
        except (ClientError, BotoCoreError) as exc:
            raise _storage_error("delete", exc) from exc


def _storage_error(operation: str, exc: Exception) -> ExternalServiceError:
    # The exception text names the bucket and key, never credentials.
    logger.warning("storage_call_failed", operation=operation, error=str(exc))
    return ExternalServiceError("File storage is unavailable. Try again later.")


# ---------------------------------------------------------------------------
# In-memory fake (tests)


@dataclass
class InMemoryStorage:
    """Keeps object metadata in a dict. ``put`` stands in for the client's upload."""

    base_url: str = "https://storage.test"
    objects: dict[tuple[Bucket, str], StoredObject] = field(default_factory=dict)
    bodies: dict[tuple[Bucket, str], bytes] = field(default_factory=dict)

    def put(self, bucket: Bucket, key: str, *, size: int, content_type: str | None) -> None:
        self.objects[(bucket, key)] = StoredObject(size=size, content_type=content_type)

    def presign_put(
        self, bucket: Bucket, key: str, *, content_type: str, size: int, expires_in: int
    ) -> str:
        return f"{self.base_url}/{bucket}/{key}?method=PUT&expires_in={expires_in}"

    def presign_get(self, bucket: Bucket, key: str, *, expires_in: int) -> str:
        return f"{self.base_url}/{bucket}/{key}?method=GET&expires_in={expires_in}"

    def public_url(self, key: str) -> str:
        return f"{self.base_url}/public/{key}"

    async def head(self, bucket: Bucket, key: str) -> StoredObject | None:
        return self.objects.get((bucket, key))

    async def put_object(
        self,
        bucket: Bucket,
        key: str,
        body: bytes,
        *,
        content_type: str,
        content_disposition: str | None = None,
    ) -> None:
        self.objects[(bucket, key)] = StoredObject(size=len(body), content_type=content_type)
        self.bodies[(bucket, key)] = body

    async def delete(self, bucket: Bucket, key: str) -> None:
        self.objects.pop((bucket, key), None)


# ---------------------------------------------------------------------------
# Dependency


@lru_cache
def _s3_storage(
    region: str,
    access_key_id: str,
    secret_access_key: str,
    public_bucket: str,
    private_bucket: str,
    endpoint_url: str | None,
    public_endpoint_url: str | None,
) -> Storage:
    return S3Storage(
        region=region,
        access_key_id=access_key_id,
        secret_access_key=secret_access_key,
        buckets={"public": public_bucket, "private": private_bucket},
        endpoint_url=endpoint_url,
        public_endpoint_url=public_endpoint_url,
    )


@lru_cache
def _cloudinary_storage(cloudinary_url: str, relay_base_url: str) -> Storage:
    # Imported here: app.core.cloudinary imports this module.
    from app.core.cloudinary import CloudinaryStorage, parse_cloudinary_url

    return CloudinaryStorage(parse_cloudinary_url(cloudinary_url), relay_base_url=relay_base_url)


def get_storage(settings: Annotated[Settings, Depends(get_settings)]) -> Storage:
    if settings.storage_provider == "cloudinary":
        # Settings checked CLOUDINARY_URL is set.
        assert settings.cloudinary_url is not None  # noqa: S101
        return _cloudinary_storage(
            settings.cloudinary_url.get_secret_value(), settings.public_api_base_url
        )
    # Settings checked every S3 value is set.
    assert settings.s3_region and settings.s3_access_key_id  # noqa: S101
    assert settings.s3_secret_access_key and settings.s3_public_bucket  # noqa: S101
    assert settings.s3_private_bucket  # noqa: S101
    return _s3_storage(
        settings.s3_region,
        settings.s3_access_key_id,
        settings.s3_secret_access_key.get_secret_value(),
        settings.s3_public_bucket,
        settings.s3_private_bucket,
        settings.s3_endpoint_url,
        settings.s3_public_endpoint_url,
    )


StorageDep = Annotated[Storage, Depends(get_storage)]
