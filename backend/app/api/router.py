"""The versioned API router. Each module's router is included here."""

from fastapi import APIRouter

from app.modules.addresses.router import router as addresses_router
from app.modules.auth.router import me_router
from app.modules.auth.router import router as auth_router
from app.modules.devices.router import router as devices_router
from app.modules.system.router import router as system_router
from app.modules.users.router import router as users_router

API_V1_PREFIX = "/api/v1"

api_router = APIRouter(prefix=API_V1_PREFIX)
api_router.include_router(system_router)
api_router.include_router(auth_router)
api_router.include_router(me_router)
api_router.include_router(users_router)
api_router.include_router(addresses_router)
api_router.include_router(devices_router)
