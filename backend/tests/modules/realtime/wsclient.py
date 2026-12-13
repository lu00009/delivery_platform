"""A minimal in-process WebSocket client for an ASGI app.

httpx's ASGI transport has no WebSockets, and Starlette's ``TestClient``
runs the app on another event loop, where the test's database connection
cannot be used. This drives the app's ASGI callable directly on the test's
loop, so two ``create_app`` instances in one test act as two API containers
sharing Redis.
"""

import asyncio
import contextlib
import json
from types import TracebackType
from typing import Any, Self

from starlette.types import ASGIApp, Message

WAIT_SECONDS = 3.0
SILENCE_SECONDS = 0.4


class Closed(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"closed with {code}")
        self.code = code


class AsgiWebSocket:
    def __init__(self, app: ASGIApp, url: str) -> None:
        path, _, query = url.partition("?")
        self._app = app
        self._scope: dict[str, Any] = {
            "type": "websocket",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "scheme": "ws",
            "server": ("test", 80),
            "client": ("127.0.0.1", 50000),
            "root_path": "",
            "path": path,
            "raw_path": path.encode(),
            "query_string": query.encode(),
            "headers": [(b"host", b"test")],
            "subprotocols": [],
            "state": {},
        }
        self._to_app: asyncio.Queue[Message] = asyncio.Queue()
        self._from_app: asyncio.Queue[Message] = asyncio.Queue()
        self._task: asyncio.Future[None] | None = None
        self.close_code: int | None = None

    async def _receive(self) -> Message:
        return await self._to_app.get()

    async def _send(self, message: Message) -> None:
        await self._from_app.put(message)

    async def __aenter__(self) -> Self:
        """Returns once the server accepted (or refused) the handshake."""
        self._task = asyncio.ensure_future(self._app(self._scope, self._receive, self._send))
        await self._to_app.put({"type": "websocket.connect"})
        first = await self._next(WAIT_SECONDS)
        if first["type"] == "websocket.close":
            self.close_code = int(first.get("code", 1000))
        elif first["type"] != "websocket.accept":
            raise AssertionError(f"unexpected handshake reply: {first}")
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.disconnect()

    async def _next(self, within: float) -> Message:
        return await asyncio.wait_for(self._from_app.get(), within)

    async def receive(self, within: float = WAIT_SECONDS) -> dict[str, Any]:
        """The next message, pings included; raises ``Closed`` if the server closed."""
        if self.close_code is not None:
            raise Closed(self.close_code)
        message = await self._next(within)
        if message["type"] == "websocket.close":
            self.close_code = int(message.get("code", 1000))
            raise Closed(self.close_code)
        payload: dict[str, Any] = json.loads(message["text"])
        return payload

    async def receive_event(self, within: float = WAIT_SECONDS) -> dict[str, Any]:
        """The next message that is not a ping."""
        while True:
            message = await self.receive(within)
            if message["type"] != "ping":
                return message

    async def events(self, count: int) -> list[dict[str, Any]]:
        return [await self.receive_event() for _ in range(count)]

    async def assert_silent(self, seconds: float = SILENCE_SECONDS) -> None:
        """No event (pings aside) arrives within ``seconds``."""
        with contextlib.suppress(TimeoutError):
            message = await self.receive_event(seconds)
            raise AssertionError(f"expected no message, got {message}")

    async def expect_close(self, within: float = WAIT_SECONDS) -> int:
        """Wait for the server to close, skipping messages; returns the close code."""
        while True:
            try:
                await self.receive(within)
            except Closed as closed:
                return closed.code

    async def send_json(self, payload: dict[str, Any]) -> None:
        await self._to_app.put({"type": "websocket.receive", "text": json.dumps(payload)})

    async def disconnect(self) -> None:
        if self._task is None:
            return
        if not self._task.done():
            await self._to_app.put({"type": "websocket.disconnect", "code": 1000})
        await asyncio.wait_for(self._task, WAIT_SECONDS)
