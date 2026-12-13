from typing import Annotated

from fastapi import APIRouter, Depends, Query, WebSocket
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.session import get_sessionmaker
from app.modules.realtime import service
from app.modules.realtime.hub import Hub
from app.modules.realtime.schemas import CloseCode

# Mounted at the root (/ws), not under /api/v1: the socket is not a versioned REST resource.
router = APIRouter(tags=["realtime"])


@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    sessionmaker: Annotated[async_sessionmaker[AsyncSession], Depends(get_sessionmaker)],
    settings: Annotated[Settings, Depends(get_settings)],
    token: Annotated[str | None, Query(description="An access token from /auth.")] = None,
) -> None:
    """Live order signals: see ``app.modules.realtime.schemas`` for the protocol.

    Closes with 4401 for a missing, invalid or expired token, 4403 for a
    suspended account and 4429 when the user already has 3 connections open.
    """
    try:
        # A short session: the socket may stay open for hours.
        async with sessionmaker() as session:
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
