"""/uploads/presign and /uploads/confirm: types, sizes, roles, ownership and the HEAD check."""

from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.storage import InMemoryStorage
from app.modules.uploads.models import Upload, UploadStatus
from app.modules.uploads.thumbnails import thumbnail_key
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory

PRESIGN_URL = "/api/v1/uploads/presign"
CONFIRM_URL = "/api/v1/uploads/confirm"
MB = 1024 * 1024

AuthHeaders = Callable[[User], dict[str, str]]


def error_code(response: Response) -> str:
    code: str = response.json()["error"]["code"]
    return code


def presign_body(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "purpose": "merchant_doc",
        "content_type": "application/pdf",
        "size": 1000,
    }
    body.update(overrides)
    return body


@pytest.fixture
async def owner(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.MERCHANT_OWNER)


@pytest.fixture
def headers(owner: User, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(owner)


async def presign(client: AsyncClient, headers: dict[str, str], **overrides: Any) -> dict[str, Any]:
    response = await client.post(PRESIGN_URL, json=presign_body(**overrides), headers=headers)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


# ---------------------------------------------------------------------------
# Presign


async def test_presign_private_document(
    client: AsyncClient, headers: dict[str, str], owner: User, db_session: AsyncSession
) -> None:
    response = await client.post(PRESIGN_URL, json=presign_body(), headers=headers)

    assert response.status_code == 201, response.text
    body = response.json()
    key = body["object_key"]
    assert key.startswith("merchant-docs/") and key.endswith(".pdf")
    assert body["upload_url"].startswith(f"https://storage.test/private/{key}?method=PUT")
    assert body["expires_in"] == 300
    assert body["method"] == "PUT"
    assert body["headers"] == {"Content-Type": "application/pdf"}
    upload = await db_session.scalar(select(Upload).where(Upload.object_key == key))
    assert upload is not None
    assert upload.owner_user_id == owner.id
    assert upload.status is UploadStatus.PENDING
    assert upload.size_bytes == 1000


async def test_presign_public_image(client: AsyncClient, headers: dict[str, str]) -> None:
    body = await presign(client, headers, purpose="merchant_logo", content_type="image/webp")

    assert body["object_key"].startswith("merchant-logos/")
    assert body["object_key"].endswith(".webp")
    assert "/public/" in body["upload_url"]


async def test_object_keys_are_unique(client: AsyncClient, headers: dict[str, str]) -> None:
    first = await presign(client, headers)
    second = await presign(client, headers)

    assert first["object_key"] != second["object_key"]


async def test_content_type_is_normalised(client: AsyncClient, headers: dict[str, str]) -> None:
    body = await presign(client, headers, content_type=" Image/JPEG ")

    assert body["headers"] == {"Content-Type": "image/jpeg"}
    assert body["object_key"].endswith(".jpg")


@pytest.mark.parametrize(
    ("purpose", "content_type"),
    [
        ("merchant_doc", "image/gif"),
        ("merchant_doc", "text/html"),
        ("merchant_doc", "application/x-msdownload"),
        ("merchant_doc", "image/svg+xml"),
        ("merchant_logo", "application/pdf"),  # PDFs only for documents
        ("product_image", "application/pdf"),
    ],
)
async def test_unsupported_file_type(
    client: AsyncClient,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
    purpose: str,
    content_type: str,
) -> None:
    owner = await user_factory(role=UserRole.MERCHANT_OWNER)

    response = await client.post(
        PRESIGN_URL,
        json=presign_body(purpose=purpose, content_type=content_type),
        headers=auth_headers(owner),
    )

    assert response.status_code == 422
    assert error_code(response) == "UNSUPPORTED_FILE_TYPE"
    assert "application/x-msdownload" not in response.json()["error"]["details"]["allowed"]


@pytest.mark.parametrize(
    ("content_type", "size", "ok"),
    [
        ("image/png", 5 * MB, True),
        ("image/png", 5 * MB + 1, False),
        ("application/pdf", 10 * MB, True),
        ("application/pdf", 10 * MB + 1, False),
        ("image/jpeg", 10**18, False),
    ],
)
async def test_size_limits(
    client: AsyncClient, headers: dict[str, str], content_type: str, size: int, ok: bool
) -> None:
    response = await client.post(
        PRESIGN_URL, json=presign_body(content_type=content_type, size=size), headers=headers
    )

    if ok:
        assert response.status_code == 201
    else:
        assert response.status_code == 422
        assert error_code(response) == "FILE_TOO_LARGE"


@pytest.mark.parametrize(
    "body",
    [
        {},
        presign_body(purpose="avatar"),
        presign_body(size=0),
        presign_body(size=-1),
        presign_body(content_type=""),
        presign_body(filename="../../etc/passwd.pdf"),  # client names are never accepted
        presign_body(object_key="merchant-docs/mine.pdf"),
    ],
)
async def test_presign_validation_error(
    client: AsyncClient, headers: dict[str, str], body: dict[str, Any]
) -> None:
    response = await client.post(PRESIGN_URL, json=body, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


@pytest.mark.parametrize(
    ("role", "purpose", "allowed"),
    [
        (UserRole.CUSTOMER, "merchant_doc", False),
        (UserRole.CUSTOMER, "product_image", False),
        (UserRole.COURIER, "merchant_doc", False),
        (UserRole.COURIER, "courier_doc", True),
        (UserRole.MERCHANT_OWNER, "courier_doc", False),
        (UserRole.MERCHANT_STAFF, "product_image", True),
        (UserRole.MERCHANT_STAFF, "merchant_doc", False),
        (UserRole.ADMIN, "merchant_doc", False),
    ],
)
async def test_presign_roles(
    client: AsyncClient,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
    role: UserRole,
    purpose: str,
    allowed: bool,
) -> None:
    user = await user_factory(role=role)

    response = await client.post(
        PRESIGN_URL,
        json=presign_body(purpose=purpose, content_type="image/png"),
        headers=auth_headers(user),
    )

    if allowed:
        assert response.status_code == 201
    else:
        assert response.status_code == 403
        assert error_code(response) == "FORBIDDEN"


# ---------------------------------------------------------------------------
# Small copies (thumbnails) of public images

KB = 1024


def image_body(**overrides: Any) -> dict[str, Any]:
    return presign_body(
        purpose="product_image", content_type="image/webp", thumbnail_size=40 * KB, **overrides
    )


async def presign_image(client: AsyncClient, headers: dict[str, str]) -> tuple[str, str]:
    """A presigned image with a small copy: (object key, key of the small copy)."""
    response = await client.post(PRESIGN_URL, json=image_body(), headers=headers)
    assert response.status_code == 201, response.text
    key: str = response.json()["object_key"]
    small = thumbnail_key(key)
    assert small is not None
    return key, small


async def test_presign_with_a_small_copy(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.post(PRESIGN_URL, json=image_body(), headers=headers)

    assert response.status_code == 201, response.text
    body = response.json()
    key, small = body["object_key"], thumbnail_key(body["object_key"])
    assert small is not None and small != key and small.endswith(".webp")
    assert body["upload_url"].startswith(f"https://storage.test/public/{key}?")
    assert body["thumbnail_upload_url"].startswith(f"https://storage.test/public/{small}?")


async def test_presign_without_a_small_copy(client: AsyncClient, headers: dict[str, str]) -> None:
    body = await presign(client, headers, purpose="product_image", content_type="image/webp")

    assert body["thumbnail_upload_url"] is None
    assert thumbnail_key(body["object_key"]) is None


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"thumbnail_size": 300 * KB + 1}, "FILE_TOO_LARGE"),
        ({"thumbnail_size": 0}, "VALIDATION_FAILED"),
        # Private documents are never shown in lists.
        ({"purpose": "merchant_doc"}, "VALIDATION_FAILED"),
    ],
)
async def test_presign_rejects_a_bad_small_copy(
    client: AsyncClient, headers: dict[str, str], overrides: dict[str, Any], code: str
) -> None:
    response = await client.post(PRESIGN_URL, json={**image_body(), **overrides}, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == code


async def test_confirm_checks_the_small_copy_too(
    client: AsyncClient, headers: dict[str, str], storage: InMemoryStorage
) -> None:
    key, small = await presign_image(client, headers)
    storage.put("public", key, size=1000, content_type="image/webp")

    missing = await client.post(CONFIRM_URL, json={"object_key": key}, headers=headers)
    storage.put("public", small, size=40 * KB, content_type="image/webp")
    complete = await client.post(CONFIRM_URL, json={"object_key": key}, headers=headers)

    assert missing.status_code == 409
    assert error_code(missing) == "UPLOAD_NOT_RECEIVED"
    assert complete.status_code == 200, complete.text
    assert complete.json()["public_url"] == f"https://storage.test/public/{key}"


@pytest.mark.parametrize(
    ("image_size", "small_size", "small_type"),
    [
        (1000, 300 * KB + 1, "image/webp"),
        (1000, 40 * KB, "text/html"),
        (1000, 40 * KB, None),
        (1001, 40 * KB, "image/webp"),
    ],
)
async def test_confirm_mismatch_deletes_both_files(
    client: AsyncClient,
    headers: dict[str, str],
    storage: InMemoryStorage,
    image_size: int,
    small_size: int,
    small_type: str | None,
) -> None:
    key, small = await presign_image(client, headers)
    storage.put("public", key, size=image_size, content_type="image/webp")
    storage.put("public", small, size=small_size, content_type=small_type)

    response = await client.post(CONFIRM_URL, json={"object_key": key}, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "UPLOAD_MISMATCH"
    assert storage.objects == {}


# ---------------------------------------------------------------------------
# Confirm


async def test_confirm(
    client: AsyncClient, headers: dict[str, str], storage: InMemoryStorage, db_session: AsyncSession
) -> None:
    key = (await presign(client, headers))["object_key"]
    storage.put("private", key, size=1000, content_type="application/pdf")

    response = await client.post(CONFIRM_URL, json={"object_key": key}, headers=headers)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "object_key": key,
        "purpose": "merchant_doc",
        "content_type": "application/pdf",
        "size": 1000,
        "status": "confirmed",
        "public_url": None,
    }
    upload = await db_session.scalar(select(Upload).where(Upload.object_key == key))
    assert upload is not None
    await db_session.refresh(upload)
    assert upload.status is UploadStatus.CONFIRMED
    assert upload.confirmed_at is not None


async def test_confirm_public_image_returns_public_url(
    client: AsyncClient, headers: dict[str, str], storage: InMemoryStorage
) -> None:
    key = (await presign(client, headers, purpose="merchant_logo", content_type="image/png"))[
        "object_key"
    ]
    storage.put("public", key, size=1000, content_type="image/png")

    response = await client.post(CONFIRM_URL, json={"object_key": key}, headers=headers)

    assert response.json()["public_url"] == f"https://storage.test/public/{key}"


async def test_confirm_twice_is_idempotent(
    client: AsyncClient, headers: dict[str, str], storage: InMemoryStorage
) -> None:
    key = (await presign(client, headers))["object_key"]
    storage.put("private", key, size=1000, content_type="application/pdf")
    first = await client.post(CONFIRM_URL, json={"object_key": key}, headers=headers)

    second = await client.post(CONFIRM_URL, json={"object_key": key}, headers=headers)

    assert second.status_code == 200
    assert second.json() == first.json()


async def test_confirm_before_upload(client: AsyncClient, headers: dict[str, str]) -> None:
    key = (await presign(client, headers))["object_key"]

    response = await client.post(CONFIRM_URL, json={"object_key": key}, headers=headers)

    assert response.status_code == 409
    assert error_code(response) == "UPLOAD_NOT_RECEIVED"


@pytest.mark.parametrize(
    ("size", "content_type"),
    [(1001, "application/pdf"), (1000, "text/html"), (1000, None)],
)
async def test_confirm_mismatch_deletes_the_object(
    client: AsyncClient,
    headers: dict[str, str],
    storage: InMemoryStorage,
    db_session: AsyncSession,
    size: int,
    content_type: str | None,
) -> None:
    key = (await presign(client, headers))["object_key"]
    storage.put("private", key, size=size, content_type=content_type)

    response = await client.post(CONFIRM_URL, json={"object_key": key}, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "UPLOAD_MISMATCH"
    assert response.json()["error"]["details"]["expected"] == {
        "size": 1000,
        "content_type": "application/pdf",
    }
    assert ("private", key) not in storage.objects
    upload = await db_session.scalar(select(Upload).where(Upload.object_key == key))
    assert upload is not None and upload.status is UploadStatus.PENDING


async def test_confirm_unknown_key(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.post(
        CONFIRM_URL, json={"object_key": "merchant-docs/nope.pdf"}, headers=headers
    )

    assert response.status_code == 404
    assert error_code(response) == "UPLOAD_NOT_FOUND"


async def test_confirm_another_users_upload(
    client: AsyncClient,
    headers: dict[str, str],
    storage: InMemoryStorage,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
) -> None:
    key = (await presign(client, headers))["object_key"]
    storage.put("private", key, size=1000, content_type="application/pdf")
    intruder = await user_factory(role=UserRole.MERCHANT_OWNER)

    response = await client.post(
        CONFIRM_URL, json={"object_key": key}, headers=auth_headers(intruder)
    )

    assert response.status_code == 404
    assert error_code(response) == "UPLOAD_NOT_FOUND"


@pytest.mark.parametrize("body", [{}, {"object_key": ""}, {"object_key": "k", "size": 1}])
async def test_confirm_validation_error(
    client: AsyncClient, headers: dict[str, str], body: dict[str, Any]
) -> None:
    response = await client.post(CONFIRM_URL, json=body, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


# ---------------------------------------------------------------------------
# Unauthorised


@pytest.mark.parametrize(
    ("url", "body"), [(PRESIGN_URL, presign_body()), (CONFIRM_URL, {"object_key": "k"})]
)
async def test_unauthorized(client: AsyncClient, url: str, body: dict[str, Any]) -> None:
    response = await client.post(url, json=body)

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"
