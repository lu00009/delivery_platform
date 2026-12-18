from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, WebSocket
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ErrorResponse
from app.core.redis import get_redis
from app.db.session import get_sessionmaker
from app.modules.auth.dependencies import CurrentUser
from app.modules.realtime import service
from app.modules.realtime.hub import Hub
from app.modules.realtime.schemas import CloseCode, TicketOut

# Mounted at the root (/ws), not under /api/v1: the socket is not a versioned REST resource.
router = APIRouter(tags=["realtime"])
# The ticket is an ordinary authenticated call, under /api/v1.
ticket_router = APIRouter(prefix="/realtime", tags=["realtime"])

RedisDep = Annotated[Redis, Depends(get_redis)]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@ticket_router.post("/ticket", response_model=TicketOut, responses=_errors(401, 403))
async def create_ticket(user: CurrentUser, redis: RedisDep) -> TicketOut:
    """A one-time ticket for ``/ws?ticket=...``, valid for 30 seconds.

    For web apps, whose access token sits in an httpOnly cookie that browser
    JavaScript cannot read. Mobile apps connect with ``?token=`` directly.
    """
    return await service.issue_ticket(redis, user)


@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    sessionmaker: Annotated[async_sessionmaker[AsyncSession], Depends(get_sessionmaker)],
    settings: Annotated[Settings, Depends(get_settings)],
    redis: RedisDep,
    token: Annotated[str | None, Query(description="An access token from /auth.")] = None,
    ticket: Annotated[
        str | None, Query(description="A ticket from POST /api/v1/realtime/ticket.")
    ] = None,
) -> None:
    """Live order signals: see ``app.modules.realtime.schemas`` for the protocol.

    Authenticates with ``token`` (an access token) or ``ticket`` (one-time).
    Closes with 4401 for a missing, invalid or expired token or ticket, 4403
    for a suspended account and 4429 when the user already has 3 connections open.
    """
    try:
        # A short session: the socket may stay open for hours.
        async with sessionmaker() as session:
            if ticket and not token:
                subscriber = await service.subscriber_for_ticket(session, redis, ticket)
            else:
                subscriber = await service.subscriber_for_token(session, settings, token)
    except AppError as exc:
        code = CloseCode.UNAUTHORIZED if exc.http_status == 401 else CloseCode.FORBIDDEN
        # Accept first: a close before the handshake reaches browsers as a bare
        # HTTP 403, without the code.
        await websocket.accept()
        await websocket.close(code=code)
        return
    hub: Hub = websocket.app.state.realtime_hub
    await hub.serve(websocket, subscriber)
