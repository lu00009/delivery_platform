"""PUT /uploads/relay/{token}: the checks made before a file is sent to Cloudinary.

Storing the file calls Cloudinary itself, so the success path is checked
against a real Cloudinary account, not here.
"""

from collections.abc import Callable

import pytest
from fastapi import FastAPI
from httpx import AsyncClient, Response

from app.core.cloudinary import CloudinaryCredentials, CloudinaryStorage
from app.core.storage import get_storage
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory

PRESIGN_URL = "/api/v1/uploads/presign"
RELAY_PREFIX = "https://api.example.test/api/v1/uploads/relay/"
CREDENTIALS = CloudinaryCredentials(cloud_name="demo-cloud", api_key="k", api_secret="s")

AuthHeaders = Callable[[User], dict[str, str]]


def error_code(response: Response) -> str:
    code: str = response.json()["error"]["code"]
    return code


@pytest.fixture
def cloudinary(app: FastAPI) -> CloudinaryStorage:
    storage = CloudinaryStorage(CREDENTIALS, relay_base_url="https://api.example.test")
    app.dependency_overrides[get_storage] = lambda: storage
    return storage


@pytest.fixture
async def headers(user_factory: UserFactory, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(await user_factory(role=UserRole.MERCHANT_OWNER))


async def presign_relay_path(client: AsyncClient, headers: dict[str, str]) -> str:
    response = await client.post(
        PRESIGN_URL,
        json={"purpose": "merchant_logo", "content_type": "image/png", "size": 4},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    url: str = response.json()["upload_url"]
    assert url.startswith(RELAY_PREFIX)
    return "/api/v1/uploads/relay/" + url.removeprefix(RELAY_PREFIX)


@pytest.mark.usefixtures("cloudinary")
async def test_presign_points_at_the_relay(client: AsyncClient, headers: dict[str, str]) -> None:
    await presign_relay_path(client, headers)


@pytest.mark.usefixtures("cloudinary")
@pytest.mark.parametrize(
    ("body", "content_type"),
    [(b"12345", "image/png"), (b"123", "image/png"), (b"1234", "image/jpeg"), (b"1234", "")],
)
async def test_relay_rejects_a_different_size_or_type(
    client: AsyncClient, headers: dict[str, str], body: bytes, content_type: str
) -> None:
    path = await presign_relay_path(client, headers)

    response = await client.put(path, content=body, headers={"Content-Type": content_type})

    assert response.status_code == 422
    assert error_code(response) == "UPLOAD_MISMATCH"


@pytest.mark.usefixtures("cloudinary")
async def test_relay_rejects_a_changed_token(client: AsyncClient, headers: dict[str, str]) -> None:
    path = await presign_relay_path(client, headers)

    response = await client.put(
        path[:-2] + "xx", content=b"1234", headers={"Content-Type": "image/png"}
    )

    assert response.status_code == 403
    assert error_code(response) == "UPLOAD_URL_INVALID"


async def test_relay_rejects_an_expired_token(
    client: AsyncClient, cloudinary: CloudinaryStorage
) -> None:
    url = cloudinary.presign_put("public", "p.png", content_type="image/png", size=4, expires_in=-1)

    response = await client.put(
        "/api/v1/uploads/relay/" + url.removeprefix(RELAY_PREFIX),
        content=b"1234",
        headers={"Content-Type": "image/png"},
    )

    assert response.status_code == 403
    assert error_code(response) == "UPLOAD_URL_INVALID"


async def test_relay_is_not_found_when_files_are_on_s3(client: AsyncClient) -> None:
    response = await client.put(
        "/api/v1/uploads/relay/abc.def", content=b"1", headers={"Content-Type": "image/png"}
    )

    assert response.status_code == 404
    assert error_code(response) == "NOT_FOUND"
