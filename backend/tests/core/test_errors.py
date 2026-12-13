from typing import Any

import pytest
from httpx import AsyncClient, Response

from app.core.errors import (
    AppError,
    Conflict,
    ExternalServiceError,
    Forbidden,
    NotFound,
    RateLimited,
    Unauthorized,
    ValidationFailed,
)
from tests.conftest import LEAKY_MESSAGE, TEST_ROUTES_PREFIX


def assert_envelope(response: Response, *, status: int, code: str) -> dict[str, Any]:
    assert response.status_code == status
    body = response.json()
    assert set(body) == {"error"}
    error: dict[str, Any] = body["error"]
    assert set(error) == {"code", "message", "details", "request_id"}
    assert error["code"] == code
    assert isinstance(error["message"], str) and error["message"]
    assert isinstance(error["details"], dict)
    assert error["request_id"] == response.headers["X-Request-ID"]
    return error


async def test_unknown_route_returns_404_envelope(client: AsyncClient) -> None:
    response = await client.get("/api/v1/does-not-exist")

    error = assert_envelope(response, status=404, code="NOT_FOUND")
    assert error["details"] == {}


async def test_wrong_method_returns_405_envelope(client: AsyncClient) -> None:
    response = await client.post("/api/v1/health")

    assert_envelope(response, status=405, code="METHOD_NOT_ALLOWED")
    assert response.headers["Allow"] == "GET"


async def test_validation_error_returns_422_envelope(client: AsyncClient) -> None:
    response = await client.post(
        f"{TEST_ROUTES_PREFIX}/items", json={"name": "", "quantity": "secret-input"}
    )

    error = assert_envelope(response, status=422, code="VALIDATION_FAILED")
    errors = error["details"]["errors"]
    assert {tuple(e["loc"]) for e in errors} == {("body", "name"), ("body", "quantity")}
    for item in errors:
        assert set(item) == {"loc", "msg", "type"}
    # Submitted values are never echoed back.
    assert "secret-input" not in response.text


async def test_invalid_json_returns_422_envelope(client: AsyncClient) -> None:
    response = await client.post(
        f"{TEST_ROUTES_PREFIX}/items",
        content=b"{not json",
        headers={"Content-Type": "application/json"},
    )

    assert_envelope(response, status=422, code="VALIDATION_FAILED")


async def test_unhandled_exception_returns_500_without_leaking(client: AsyncClient) -> None:
    response = await client.get(f"{TEST_ROUTES_PREFIX}/boom")

    error = assert_envelope(response, status=500, code="INTERNAL_ERROR")
    assert error["details"] == {}
    assert LEAKY_MESSAGE not in response.text
    assert "Traceback" not in response.text
    assert "RuntimeError" not in response.text


async def test_app_error_returns_its_code_message_and_details(client: AsyncClient) -> None:
    response = await client.get(f"{TEST_ROUTES_PREFIX}/missing")

    error = assert_envelope(response, status=404, code="NOT_FOUND")
    assert error["message"] == "Order not found."
    assert error["details"] == {"order_id": "abc"}


@pytest.mark.parametrize(
    ("error_class", "status", "code"),
    [
        (ValidationFailed, 422, "VALIDATION_FAILED"),
        (Unauthorized, 401, "UNAUTHORIZED"),
        (Forbidden, 403, "FORBIDDEN"),
        (NotFound, 404, "NOT_FOUND"),
        (Conflict, 409, "CONFLICT"),
        (RateLimited, 429, "RATE_LIMITED"),
        (ExternalServiceError, 502, "EXTERNAL_SERVICE_ERROR"),
    ],
)
def test_app_error_subclass_defaults(error_class: type[AppError], status: int, code: str) -> None:
    error = error_class()

    assert error.http_status == status
    assert error.code == code
    assert error.message
    assert error.details == {}


def test_app_error_overrides() -> None:
    error = Conflict("Order already paid.", code="ORDER_ALREADY_PAID", details={"id": 1})

    assert (error.code, error.message, error.details) == (
        "ORDER_ALREADY_PAID",
        "Order already paid.",
        {"id": 1},
    )
    assert error.http_status == 409
