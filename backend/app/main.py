from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import REQUEST_ID_HEADER, BodySizeLimitMiddleware, RequestContextMiddleware
from app.core.redis import get_redis
from app.core.sentry import init_sentry
from app.db.session import get_engine
from app.modules.realtime.hub import Hub
from app.modules.realtime.router import router as realtime_router

MAX_REQUEST_BODY_BYTES = 10 * 1024 * 1024  # 10 MB
GZIP_MINIMUM_SIZE = 1000


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    await app.state.realtime_hub.stop()
    await get_engine().dispose()
    await get_redis().aclose()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()  # fails fast on missing or unsafe configuration
    configure_logging(settings)
    init_sentry(settings)

    app = FastAPI(
        title="Delivery Platform API",
        docs_url=None if settings.env == "prod" else "/docs",
        redoc_url=None,
        lifespan=lifespan,
    )
    register_exception_handlers(app)
    app.include_router(api_router)
    app.include_router(realtime_router)
    # One per process; it subscribes to Redis when the first socket connects.
    app.state.realtime_hub = Hub(settings.redis_url)

    # The last middleware added runs first. Request order:
    # CORS -> RequestContext -> GZip -> BodySizeLimit -> exception handlers -> routes.
    # CORS is outermost so even the 500 envelope from RequestContext gets CORS headers.
    app.add_middleware(BodySizeLimitMiddleware, max_body_size=MAX_REQUEST_BODY_BYTES)
    app.add_middleware(GZipMiddleware, minimum_size=GZIP_MINIMUM_SIZE)
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[REQUEST_ID_HEADER],
    )
    return app


app = create_app()
