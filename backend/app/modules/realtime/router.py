from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, WebSocket, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ErrorResponse
from app.core.redis import get_redis
from app.db.session import get_sessionmaker
from app.modules.auth.dependencies import CurrentUser
from app.modules.realtime import service
from app.modules.realtime.hub import Hub
from app.modules.realtime.schemas import CloseCode, WsTicketOut

# Mounted at the root (/ws), not under /api/v1: the socket is not a versioned REST resource.
router = APIRouter(tags=["realtime"])
# The ticket endpoint is a REST resource: under /api/v1.
api_router = APIRouter(prefix="/realtime", tags=["realtime"])

RedisDep = Annotated[Redis, Depends(get_redis)]


def utc_now() -> datetime:
    """The request's clock; tests override it to pin "now"."""
    return datetime.now(UTC)


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@api_router.post(
    "/tickets",
    response_model=WsTicketOut,
    status_code=status.HTTP_201_CREATED,
    responses=_errors(401, 403),
)
async def create_ticket(
    user: CurrentUser, redis: RedisDep, now: Annotated[datetime, Depends(utc_now)]
) -> WsTicketOut:
    """A one-time ticket for ``/ws?ticket=``, valid for 30 s. Any signed-in user.

    For web apps, whose browsers never see the access token: their server asks
    for the ticket with the token and hands only the ticket to the page.
    """
    return await service.issue_ticket(redis, user, now)


@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    sessionmaker: Annotated[async_sessionmaker[AsyncSession], Depends(get_sessionmaker)],
    settings: Annotated[Settings, Depends(get_settings)],
    redis: RedisDep,
    token: Annotated[str | None, Query(description="An access token from /auth.")] = None,
    ticket: Annotated[
        str | None,
        Query(max_length=128, description="Instead of token: from POST /api/v1/realtime/tickets."),
    ] = None,
) -> None:
    """Live order signals: see ``app.modules.realtime.schemas`` for the protocol.

    Authenticates with ``token`` (apps) or a one-time ``ticket`` (web). Closes
    with 4401 for a missing, invalid, expired or used token or ticket, 4403
    for a suspended account and 4429 when the user already has 3 connections open.
    """
    try:
        # A short session: the socket may stay open for hours.
        async with sessionmaker() as session:
            if ticket:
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
