"""Pure ASGI middleware: request context / access log, and request body limit.

Pure ASGI (not ``BaseHTTPMiddleware``) so contextvars bound here, such as
``request_id``, are visible to the endpoint and the exception handlers.
"""

import re
import time
from uuid import uuid4

import sentry_sdk
import structlog
from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import error_response, internal_error_response

REQUEST_ID_HEADER = "X-Request-ID"
# An incoming ID is reused only if it is short and plain, so clients cannot
# inject arbitrary text into logs or response headers.
_VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")

access_logger = structlog.get_logger("app.access")
error_logger = structlog.get_logger("app.errors")


def _request_id(scope: Scope) -> str:
    incoming = Headers(scope=scope).get(REQUEST_ID_HEADER)
    if incoming and _VALID_REQUEST_ID.fullmatch(incoming):
        return incoming
    return uuid4().hex


class RequestContextMiddleware:
    """Assign a request ID, log every request, and catch unhandled exceptions.

    - Accepts a valid incoming ``X-Request-ID`` or generates one, binds it to
      the structlog context and returns it in the response header.
    - Logs method, path (no query string), status and duration_ms. Request
      bodies are never logged.
    - Turns any unhandled exception into the 500 ``INTERNAL_ERROR`` envelope.
      The traceback goes to the log and to Sentry, never to the response.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = _request_id(scope)
        scope.setdefault("state", {})["request_id"] = request_id
        tokens = structlog.contextvars.bind_contextvars(request_id=request_id)

        status_code = 500
        response_started = False
        start = time.perf_counter()

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code, response_started
            if message["type"] == "http.response.start":
                response_started = True
                status_code = message["status"]
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        except Exception as exc:
            error_logger.error("unhandled_exception", exc_info=exc)
            sentry_sdk.capture_exception(exc)
            if response_started:
                # Headers are already sent; all we can do is drop the connection.
                raise
            response = internal_error_response(scope)
            await response(scope, receive, send_with_request_id)
        finally:
            access_logger.info(
                "request",
                method=scope["method"],
                path=scope["path"],
                status=status_code,
                duration_ms=round((time.perf_counter() - start) * 1000, 2),
            )
            structlog.contextvars.reset_contextvars(**tokens)


class BodySizeLimitMiddleware:
    """Reject request bodies larger than ``max_body_size`` bytes with 413.

    A declared Content-Length over the limit is rejected before the app runs.
    Bodies without one (chunked) are counted as they stream in; going over
    raises a 413 ``HTTPException`` that the exception handlers render.
    """

    def __init__(self, app: ASGIApp, max_body_size: int) -> None:
        self.app = app
        self.max_body_size = max_body_size

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        content_length = Headers(scope=scope).get("content-length")
        if content_length and content_length.isdigit() and int(content_length) > self.max_body_size:
            response = error_response(
                scope=scope,
                http_status=413,
                code="PAYLOAD_TOO_LARGE",
                message=f"Request body exceeds {self.max_body_size} bytes.",
            )
            await response(scope, receive, send)
            return

        received = 0

        async def receive_with_limit() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_body_size:
                    raise StarletteHTTPException(
                        status_code=413,
                        detail=f"Request body exceeds {self.max_body_size} bytes.",
                    )
            return message

        await self.app(scope, receive_with_limit, send)
