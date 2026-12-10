"""The versioned API router. Each module's router is included here."""

from fastapi import APIRouter

from app.modules.auth.router import me_router
from app.modules.auth.router import router as auth_router
from app.modules.system.router import router as system_router

API_V1_PREFIX = "/api/v1"

api_router = APIRouter(prefix=API_V1_PREFIX)
api_router.include_router(system_router)
api_router.include_router(auth_router)
api_router.include_router(me_router)
