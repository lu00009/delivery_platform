"""The WebSocket hub of one API process.

Each API container runs one ``Hub`` (``app.state.realtime_hub``). It keeps
the connections open on this process, indexed by topic, and one Redis
subscription to ``ORDER_EVENTS_CHANNEL`` (the outbox relay's order events)
and ``DIRECT_CHANNEL`` (messages already addressed to topics, such as
courier locations). Every process receives every message and delivers it to
its own connections, so a client gets its events whichever container it is
connected to.

**Connection cap.** A user may hold ``max_per_user`` connections across all
processes, counted in a Redis sorted set ``rt:conns:<user id>`` of connection
ids scored by when they lapse. Each heartbeat pushes its connection's score
forward, so the slots of a process that died lapse on their own within
``pong_timeout + ping_interval``. A connection over the cap is closed with
4429.

**Heartbeat.** The server sends ``ping`` every ``ping_interval`` seconds and
closes the connection (4408) once ``pong_timeout`` seconds pass without a
``pong``.

**Back-pressure.** Each connection has a bounded send queue. A client that
falls ``send_queue_size`` messages behind is closed (1013): it reconnects
and reloads rather than reading stale signals.

**Losing Redis.** If the subscription drops, messages may have been missed,
so every connection is closed (1012); clients reconnect and reload. The hub
subscribes again with backoff.
"""

import asyncio
import contextlib
import json
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Final

import structlog
from pydantic import ValidationError
from redis.asyncio import Redis
from starlette.websockets import WebSocket, WebSocketState

from app.core.redis import REDIS_TIMEOUT_SECONDS
from app.modules.orders.outbox import ORDER_EVENTS_CHANNEL
from app.modules.realtime import routing
from app.modules.realtime.routing import Routed
from app.modules.realtime.schemas import (
    DIRECT_CHANNEL,
    ClientMessage,
    CloseCode,
    MessageType,
    ServerMessage,
)
from app.modules.realtime.service import Subscriber

logger = structlog.get_logger(__name__)

PING_INTERVAL_SECONDS: Final = 25.0
PONG_TIMEOUT_SECONDS: Final = 60.0
MAX_CONNECTIONS_PER_USER: Final = 3
SEND_QUEUE_SIZE: Final = 256
SUBSCRIBE_TIMEOUT_SECONDS: Final = 5.0
_POLL_SECONDS: Final = 1.0
_MAX_BACKOFF_SECONDS: Final = 10.0
_SLOTS_KEY = "rt:conns:{user_id}"

# Atomically: drop lapsed slots, refuse if the user is at the cap, else take one.
_ACQUIRE_SLOT = """
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', ARGV[1])
if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[3]) then
  return 0
end
redis.call('ZADD', KEYS[1], ARGV[2], ARGV[4])
redis.call('EXPIRE', KEYS[1], ARGV[5])
return 1
"""


@dataclass(eq=False)
class _Connection:
    websocket: WebSocket
    subscriber: Subscriber
    conn_id: str
    queue: asyncio.Queue[str]
    last_pong: float
    closing: asyncio.Event = field(default_factory=asyncio.Event)
    close_code: int = CloseCode.GOING_AWAY

    def offer(self, text: str) -> None:
        try:
            self.queue.put_nowait(text)
        except asyncio.QueueFull:
            logger.warning("realtime.slow_consumer", user_id=str(self.subscriber.user_id))
            self.close(CloseCode.TRY_AGAIN_LATER)

    def close(self, code: int) -> None:
        if not self.closing.is_set():
            self.close_code = code
            self.closing.set()


class Hub:
    def __init__(
        self,
        redis_url: str,
        *,
        ping_interval: float = PING_INTERVAL_SECONDS,
        pong_timeout: float = PONG_TIMEOUT_SECONDS,
        max_per_user: int = MAX_CONNECTIONS_PER_USER,
        send_queue_size: int = SEND_QUEUE_SIZE,
    ) -> None:
        self.ping_interval = ping_interval
        self.pong_timeout = pong_timeout
        self.max_per_user = max_per_user
        self.send_queue_size = send_queue_size
        self._redis_url = redis_url
        self._redis: Redis | None = None
        self._pubsub_redis: Redis | None = None
        self._reader: asyncio.Task[None] | None = None
        self._ready = asyncio.Event()
        self._by_topic: dict[str, set[_Connection]] = defaultdict(set)
        self._connections: set[_Connection] = set()

    # -----------------------------------------------------------------------
    # Lifecycle

    def _clients(self) -> tuple[Redis, Redis]:
        if self._redis is None or self._pubsub_redis is None:
            self._redis = Redis.from_url(
                self._redis_url,
                socket_connect_timeout=REDIS_TIMEOUT_SECONDS,
                socket_timeout=REDIS_TIMEOUT_SECONDS,
            )
            # No socket timeout: the subscription waits on reads by design.
            self._pubsub_redis = Redis.from_url(
                self._redis_url,
                socket_connect_timeout=REDIS_TIMEOUT_SECONDS,
                health_check_interval=30,
            )
        return self._redis, self._pubsub_redis

    async def start(self) -> None:
        """Subscribe (once per process); raises TimeoutError if Redis cannot be reached."""
        if self._reader is None or self._reader.done():
            self._reader = asyncio.create_task(self._read_forever(), name="realtime-hub-reader")
        await asyncio.wait_for(self._ready.wait(), timeout=SUBSCRIBE_TIMEOUT_SECONDS)

    async def stop(self) -> None:
        self._close_all(CloseCode.GOING_AWAY)
        if self._reader is not None:
            self._reader.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._reader
            self._reader = None
        self._ready.clear()
        for client in (self._redis, self._pubsub_redis):
            if client is not None:
                await client.aclose()
        self._redis = self._pubsub_redis = None

    @property
    def connection_count(self) -> int:
        return len(self._connections)

    # -----------------------------------------------------------------------
    # Redis subscription

    async def _read_forever(self) -> None:
        backoff = 0.5
        while True:
            _, pubsub_redis = self._clients()
            pubsub = pubsub_redis.pubsub()
            try:
                await pubsub.subscribe(ORDER_EVENTS_CHANNEL, DIRECT_CHANNEL)
                async with asyncio.timeout(SUBSCRIBE_TIMEOUT_SECONDS):
                    confirmed = 0
                    while confirmed < 2:
                        message = await pubsub.get_message(timeout=_POLL_SECONDS)
                        if message is not None and message["type"] == "subscribe":
                            confirmed += 1
                self._ready.set()
                backoff = 0.5
                while True:
                    message = await pubsub.get_message(
                        ignore_subscribe_messages=True, timeout=_POLL_SECONDS
                    )
                    if message is not None:
                        self._dispatch(message["channel"], message["data"])
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning("realtime.subscription_lost", exc_info=True)
                self._ready.clear()
                self._close_all(CloseCode.SERVICE_RESTART)
            finally:
                with contextlib.suppress(Exception):
                    await pubsub.aclose()
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, _MAX_BACKOFF_SECONDS)

    def _routed(self, channel: str, data: bytes | str) -> list[Routed]:
        payload: dict[str, Any] = json.loads(data)
        if channel == ORDER_EVENTS_CHANNEL:
            return routing.route_order_event(payload)
        return [
            Routed(
                frozenset(str(t) for t in payload["topics"]),
                ServerMessage.model_validate(payload["message"]),
            )
        ]

    def _dispatch(self, channel: bytes | str, data: bytes | str) -> None:
        name = channel.decode() if isinstance(channel, bytes) else channel
        try:
            routed = self._routed(name, data)
        except (ValueError, KeyError, TypeError, ValidationError):
            logger.warning("realtime.bad_message", channel=name, exc_info=True)
            return
        for item in routed:
            targets: set[_Connection] = set()
            for topic in item.topics:
                targets |= self._by_topic.get(topic, set())
            if not targets:
                continue
            text = item.message.model_dump_json()
            for connection in targets:
                connection.offer(text)

    # -----------------------------------------------------------------------
    # Connection slots (across processes)

    async def _acquire_slot(self, user_id: uuid.UUID, conn_id: str) -> bool:
        redis, _ = self._clients()
        now = time.time()
        lapse = self.pong_timeout + self.ping_interval
        taken = await redis.eval(
            _ACQUIRE_SLOT,
            1,
            _SLOTS_KEY.format(user_id=user_id),
            now,
            now + lapse,
            self.max_per_user,
            conn_id,
            int(lapse) + 1,
        )
        return bool(taken)

    async def _refresh_slot(self, user_id: uuid.UUID, conn_id: str) -> None:
        redis, _ = self._clients()
        lapse = self.pong_timeout + self.ping_interval
        try:
            await redis.zadd(
                _SLOTS_KEY.format(user_id=user_id), {conn_id: time.time() + lapse}, xx=True
            )
        except Exception:
            logger.warning("realtime.slot_refresh_failed", exc_info=True)

    async def _release_slot(self, user_id: uuid.UUID, conn_id: str) -> None:
        redis, _ = self._clients()
        try:
            await redis.zrem(_SLOTS_KEY.format(user_id=user_id), conn_id)
        except Exception:
            logger.warning("realtime.slot_release_failed", exc_info=True)

    # -----------------------------------------------------------------------
    # Connections

    def _add(self, connection: _Connection) -> None:
        self._connections.add(connection)
        for topic in connection.subscriber.topics:
            self._by_topic[topic].add(connection)

    def _remove(self, connection: _Connection) -> None:
        self._connections.discard(connection)
        for topic in connection.subscriber.topics:
            members = self._by_topic.get(topic)
            if members is not None:
                members.discard(connection)
                if not members:
                    del self._by_topic[topic]

    def _close_all(self, code: int) -> None:
        for connection in list(self._connections):
            connection.close(code)

    async def serve(self, websocket: WebSocket, subscriber: Subscriber) -> None:
        """Accept ``websocket`` and serve it until either side closes.

        The connection is registered before the handshake completes, so once
        the client sees it open, no message for it is missed.
        """
        conn_id = uuid.uuid4().hex
        try:
            await self.start()
            acquired = await self._acquire_slot(subscriber.user_id, conn_id)
        except Exception:
            logger.warning("realtime.unavailable", exc_info=True)
            await _reject(websocket, CloseCode.TRY_AGAIN_LATER)
            return
        if not acquired:
            await _reject(websocket, CloseCode.TOO_MANY_CONNECTIONS)
            return

        loop = asyncio.get_running_loop()
        connection = _Connection(
            websocket=websocket,
            subscriber=subscriber,
            conn_id=conn_id,
            queue=asyncio.Queue(maxsize=self.send_queue_size),
            last_pong=loop.time(),
        )
        self._add(connection)
        try:
            await websocket.accept()
            await self._run(connection)
        finally:
            self._remove(connection)
            await self._release_slot(subscriber.user_id, conn_id)

    async def _run(self, connection: _Connection) -> None:
        tasks = [
            asyncio.create_task(self._send(connection)),
            asyncio.create_task(self._receive(connection)),
            asyncio.create_task(self._heartbeat(connection)),
            asyncio.create_task(connection.closing.wait()),
        ]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        websocket = connection.websocket
        if connection.closing.is_set() and websocket.application_state == WebSocketState.CONNECTED:
            with contextlib.suppress(Exception):
                await websocket.close(code=connection.close_code)

    @staticmethod
    async def _send(connection: _Connection) -> None:
        while True:
            text = await connection.queue.get()
            try:
                await connection.websocket.send_text(text)
            except Exception:
                return  # the client is gone

    @staticmethod
    async def _receive(connection: _Connection) -> None:
        loop = asyncio.get_running_loop()
        while True:
            message = await connection.websocket.receive()
            if message["type"] == "websocket.disconnect":
                return
            text = message.get("text")
            if text is None:
                continue
            try:
                ClientMessage.model_validate_json(text)
            except ValidationError:
                continue  # only pongs mean anything
            connection.last_pong = loop.time()

    async def _heartbeat(self, connection: _Connection) -> None:
        loop = asyncio.get_running_loop()
        next_ping = loop.time() + self.ping_interval
        while True:
            deadline = connection.last_pong + self.pong_timeout
            await asyncio.sleep(max(min(next_ping, deadline) - loop.time(), 0))
            now = loop.time()
            if now >= connection.last_pong + self.pong_timeout:
                connection.close(CloseCode.PONG_TIMEOUT)
                return
            if now >= next_ping:
                connection.offer(_ping())
                next_ping = now + self.ping_interval
                await self._refresh_slot(connection.subscriber.user_id, connection.conn_id)


def _ping() -> str:
    return ServerMessage(
        type=MessageType.PING, data={}, event_id=None, ts=datetime.now(UTC)
    ).model_dump_json()


async def _reject(websocket: WebSocket, code: int) -> None:
    """Complete the handshake and close at once, so browsers can read ``code``."""
    await websocket.accept()
    await websocket.close(code=code)
