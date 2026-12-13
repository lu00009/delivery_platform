import logging
from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.main import MAX_REQUEST_BODY_BYTES, create_app
from tests.conftest import TEST_ROUTES_PREFIX


async def test_generates_request_id_when_missing(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health")

    request_id = response.headers["X-Request-ID"]
    assert len(request_id) == 32


async def test_reuses_valid_incoming_request_id(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health", headers={"X-Request-ID": "abc-123.DEF_4:5"})

    assert response.headers["X-Request-ID"] == "abc-123.DEF_4:5"


@pytest.mark.parametrize("bad_id", ["has space", "x" * 129, "line\tbreak", ""])
async def test_replaces_invalid_incoming_request_id(client: AsyncClient, bad_id: str) -> None:
    response = await client.get("/api/v1/health", headers={"X-Request-ID": bad_id})

    assert response.headers["X-Request-ID"] != bad_id
    assert len(response.headers["X-Request-ID"]) == 32


async def test_access_log_has_request_fields_and_no_body(
    client: AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)

    response = await client.post(
        f"{TEST_ROUTES_PREFIX}/items?token=query-secret",
        json={"name": "body-secret", "quantity": 1},
        headers={"X-Request-ID": "req-1"},
    )

    assert response.status_code == 200
    access = [r.msg for r in caplog.records if r.name == "app.access"]
    assert len(access) == 1
    entry = access[0]
    assert isinstance(entry, dict)
    assert entry["event"] == "request"
    assert entry["request_id"] == "req-1"
    assert entry["method"] == "POST"
    assert entry["path"] == f"{TEST_ROUTES_PREFIX}/items"
    assert entry["status"] == 200
    assert isinstance(entry["duration_ms"], float)
    assert "body-secret" not in caplog.text
    assert "query-secret" not in caplog.text


async def test_unhandled_exception_is_logged_with_request_id(
    client: AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    await client.get(f"{TEST_ROUTES_PREFIX}/boom", headers={"X-Request-ID": "req-500"})

    errors = [r.msg for r in caplog.records if r.name == "app.errors"]
    assert len(errors) == 1
    entry = errors[0]
    assert isinstance(entry, dict)
    assert entry["request_id"] == "req-500"
    assert isinstance(entry["exc_info"], RuntimeError)


async def test_body_over_limit_by_content_length_returns_413(client: AsyncClient) -> None:
    response = await client.post(
        f"{TEST_ROUTES_PREFIX}/body-size", content=b"x" * (MAX_REQUEST_BODY_BYTES + 1)
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"
    assert response.json()["error"]["request_id"] == response.headers["X-Request-ID"]


async def test_streamed_body_over_limit_returns_413(client: AsyncClient) -> None:
    chunk = b"x" * (1024 * 1024)

    async def chunks() -> AsyncIterator[bytes]:
        for _ in range(11):
            yield chunk

    # An async iterator is sent chunked, without Content-Length.
    response = await client.post(f"{TEST_ROUTES_PREFIX}/body-size", content=chunks())

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


async def test_body_at_limit_is_accepted(client: AsyncClient) -> None:
    response = await client.post(
        f"{TEST_ROUTES_PREFIX}/body-size", content=b"x" * MAX_REQUEST_BODY_BYTES
    )

    assert response.status_code == 200
    assert response.json() == {"size": MAX_REQUEST_BODY_BYTES}


async def test_large_responses_are_gzipped(client: AsyncClient) -> None:
    response = await client.get(f"{TEST_ROUTES_PREFIX}/large", headers={"Accept-Encoding": "gzip"})

    assert response.headers["Content-Encoding"] == "gzip"
    assert response.json()["text"] == "x" * 5000


@pytest.fixture
async def cors_client(settings: Settings) -> AsyncIterator[AsyncClient]:
    app: FastAPI = create_app(
        settings.model_copy(update={"cors_origins": ["https://admin.example"]})
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


async def test_cors_allows_configured_origin(cors_client: AsyncClient) -> None:
    response = await cors_client.get("/api/v1/health", headers={"Origin": "https://admin.example"})

    assert response.headers["Access-Control-Allow-Origin"] == "https://admin.example"
    assert response.headers["Access-Control-Allow-Credentials"] == "true"
    assert "X-Request-ID" in response.headers["Access-Control-Expose-Headers"]


async def test_cors_ignores_other_origins(cors_client: AsyncClient) -> None:
    response = await cors_client.get("/api/v1/health", headers={"Origin": "https://evil.example"})

    assert "Access-Control-Allow-Origin" not in response.headers
