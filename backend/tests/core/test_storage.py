"""S3Storage against a stubbed botocore client (no network), and the dependency."""

from collections.abc import Iterator
from urllib.parse import parse_qs, urlsplit

import pytest
from botocore.stub import Stubber

from app.core.config import Settings
from app.core.errors import ExternalServiceError
from app.core.storage import Bucket, InMemoryStorage, S3Storage, StoredObject, get_storage

BUCKETS: dict[Bucket, str] = {"public": "public-media", "private": "private-docs"}


def make_storage(**overrides: str | None) -> S3Storage:
    kwargs: dict[str, str | None] = {
        "endpoint_url": "http://minio:9000",
        "public_endpoint_url": "http://localhost:9000",
    }
    kwargs.update(overrides)
    return S3Storage(
        region="us-east-1",
        access_key_id="test-key",
        secret_access_key="test-secret",
        buckets=BUCKETS,
        **kwargs,
    )


@pytest.fixture
def storage() -> S3Storage:
    return make_storage()


@pytest.fixture
def stubber(storage: S3Storage) -> Iterator[Stubber]:
    with Stubber(storage._client) as stub:
        yield stub
        stub.assert_no_pending_responses()


def test_presign_put_signs_type_and_size_on_the_public_host(storage: S3Storage) -> None:
    url = storage.presign_put(
        "private", "merchant-docs/a.pdf", content_type="application/pdf", size=123, expires_in=300
    )

    parts = urlsplit(url)
    query = parse_qs(parts.query)
    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == (
        "http://localhost:9000/private-docs/merchant-docs/a.pdf"
    )
    assert query["X-Amz-Expires"] == ["300"]
    # Storage refuses a PUT with another size or type.
    assert query["X-Amz-SignedHeaders"] == ["content-length;content-type;host"]


def test_presign_get(storage: S3Storage) -> None:
    url = storage.presign_get("private", "merchant-docs/a.pdf", expires_in=300)

    assert url.startswith("http://localhost:9000/private-docs/merchant-docs/a.pdf?")
    assert parse_qs(urlsplit(url).query)["X-Amz-Expires"] == ["300"]


def test_public_url_uses_public_endpoint(storage: S3Storage) -> None:
    assert storage.public_url("product-images/a.png") == (
        "http://localhost:9000/public-media/product-images/a.png"
    )


def test_public_url_falls_back_to_endpoint() -> None:
    storage = make_storage(public_endpoint_url=None)

    assert storage.public_url("k.png") == "http://minio:9000/public-media/k.png"


def test_public_url_on_aws() -> None:
    storage = make_storage(endpoint_url=None, public_endpoint_url=None)

    assert storage.public_url("k.png") == "https://public-media.s3.us-east-1.amazonaws.com/k.png"


async def test_head_existing_object(storage: S3Storage, stubber: Stubber) -> None:
    stubber.add_response(
        "head_object",
        {"ContentLength": 42, "ContentType": "image/png"},
        {"Bucket": "public-media", "Key": "k.png"},
    )

    assert await storage.head("public", "k.png") == StoredObject(size=42, content_type="image/png")


async def test_head_missing_object(storage: S3Storage, stubber: Stubber) -> None:
    stubber.add_client_error("head_object", service_error_code="404", http_status_code=404)

    assert await storage.head("private", "missing.pdf") is None


async def test_head_storage_error(storage: S3Storage, stubber: Stubber) -> None:
    stubber.add_client_error("head_object", service_error_code="AccessDenied", http_status_code=403)

    with pytest.raises(ExternalServiceError):
        await storage.head("private", "k.pdf")


async def test_delete(storage: S3Storage, stubber: Stubber) -> None:
    stubber.add_response("delete_object", {}, {"Bucket": "private-docs", "Key": "k.pdf"})

    await storage.delete("private", "k.pdf")


async def test_delete_storage_error(storage: S3Storage, stubber: Stubber) -> None:
    stubber.add_client_error("delete_object", service_error_code="InternalError")

    with pytest.raises(ExternalServiceError):
        await storage.delete("private", "k.pdf")


def test_get_storage_builds_s3_storage_from_settings(settings: Settings) -> None:
    storage = get_storage(settings)

    assert isinstance(storage, S3Storage)
    assert get_storage(settings) is storage  # cached


async def test_in_memory_storage_round_trip() -> None:
    storage = InMemoryStorage()
    storage.put("private", "k.pdf", size=3, content_type="application/pdf")

    assert await storage.head("private", "k.pdf") == StoredObject(3, "application/pdf")
    await storage.delete("private", "k.pdf")
    assert await storage.head("private", "k.pdf") is None
