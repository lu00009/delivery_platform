"""Application errors and the exception handlers that render the error envelope.

Every error response has the shape::

    {"error": {"code": "SNAKE_CASE", "message": "...", "details": {}, "request_id": "..."}}

Services raise ``AppError`` subclasses; the handlers here turn them, request
validation errors, Starlette HTTP errors (unknown route, wrong method, body
too large) and any unhandled exception into that envelope.
"""

from collections.abc import Mapping
from http import HTTPStatus
from typing import Any, ClassVar

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import Scope

logger = structlog.get_logger(__name__)

INTERNAL_ERROR_CODE = "INTERNAL_ERROR"
INTERNAL_ERROR_MESSAGE = "An unexpected error occurred."


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)
    request_id: str | None


class ErrorResponse(BaseModel):
    error: ErrorBody


class AppError(Exception):
    """Base for every error a service raises on purpose."""

    default_code: ClassVar[str] = INTERNAL_ERROR_CODE
    default_message: ClassVar[str] = INTERNAL_ERROR_MESSAGE
    default_http_status: ClassVar[int] = 500

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        details: Mapping[str, Any] | None = None,
        http_status: int | None = None,
    ) -> None:
        self.code = code or self.default_code
        self.message = message or self.default_message
        self.details: dict[str, Any] = dict(details or {})
        self.http_status = http_status or self.default_http_status
        super().__init__(self.message)


class ValidationFailed(AppError):
    default_code = "VALIDATION_FAILED"
    default_message = "The request is invalid."
    default_http_status = 422


class Unauthorized(AppError):
    default_code = "UNAUTHORIZED"
    default_message = "Authentication is required."
    default_http_status = 401


class Forbidden(AppError):
    default_code = "FORBIDDEN"
    default_message = "You are not allowed to perform this action."
    default_http_status = 403


class NotFound(AppError):
    default_code = "NOT_FOUND"
    default_message = "The requested resource was not found."
    default_http_status = 404


class Conflict(AppError):
    default_code = "CONFLICT"
    default_message = "The request conflicts with the current state of the resource."
    default_http_status = 409


class RateLimited(AppError):
    default_code = "RATE_LIMITED"
    default_message = "Too many requests. Try again later."
    default_http_status = 429


class ExternalServiceError(AppError):
    default_code = "EXTERNAL_SERVICE_ERROR"
    default_message = "An external service failed. Try again later."
    default_http_status = 502


# Codes for errors Starlette raises itself (routing, method, body limit).
_HTTP_STATUS_CODES: dict[int, str] = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    413: "PAYLOAD_TOO_LARGE",
    415: "UNSUPPORTED_MEDIA_TYPE",
    429: "RATE_LIMITED",
}


def request_id_from_scope(scope: Scope) -> str | None:
    state = scope.get("state") or {}
    request_id = state.get("request_id")
    return request_id if isinstance(request_id, str) else None


def error_response(
    *,
    scope: Scope,
    http_status: int,
    code: str,
    message: str,
    details: Mapping[str, Any] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    body = ErrorResponse(
        error=ErrorBody(
            code=code,
            message=message,
            details=dict(details or {}),
            request_id=request_id_from_scope(scope),
        )
    )
    return JSONResponse(
        status_code=http_status,
        content=body.model_dump(mode="json"),
        headers=dict(headers) if headers else None,
    )


def internal_error_response(scope: Scope) -> JSONResponse:
    return error_response(
        scope=scope, http_status=500, code=INTERNAL_ERROR_CODE, message=INTERNAL_ERROR_MESSAGE
    )


async def app_error_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, AppError):  # only registered for this type
        raise exc
    if exc.http_status >= 500:
        logger.error("app_error", code=exc.code, http_status=exc.http_status, exc_info=exc)
    return error_response(
        scope=request.scope,
        http_status=exc.http_status,
        code=exc.code,
        message=exc.message,
        details=exc.details,
    )


async def http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, StarletteHTTPException):  # only registered for this type
        raise exc
    status = exc.status_code
    try:
        phrase = HTTPStatus(status).phrase
    except ValueError:
        phrase = "Error"
    code = _HTTP_STATUS_CODES.get(status, phrase.upper().replace(" ", "_").replace("-", "_"))
    message = exc.detail if isinstance(exc.detail, str) and exc.detail else phrase
    return error_response(
        scope=request.scope, http_status=status, code=code, message=message, headers=exc.headers
    )


async def validation_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, RequestValidationError):  # only registered for this type
        raise exc
    # "input" and "ctx" are left out: input may echo secrets (passwords, OTPs)
    # and ctx may hold objects that are not JSON-serialisable.
    errors = [
        {"loc": list(error["loc"]), "msg": error["msg"], "type": error["type"]}
        for error in exc.errors()
    ]
    return error_response(
        scope=request.scope,
        http_status=422,
        code=ValidationFailed.default_code,
        message=ValidationFailed.default_message,
        details={"errors": errors},
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Last-resort handler (Starlette's ServerErrorMiddleware).

    RequestContextMiddleware normally turns unhandled exceptions into the 500
    envelope first, so this runs only for errors raised outside it.
    """
    logger.error("unhandled_exception", exc_info=exc)
    return internal_error_response(request.scope)


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
