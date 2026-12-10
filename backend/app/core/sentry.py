import logging

import sentry_sdk
from sentry_sdk.integrations.logging import LoggingIntegration

from app.core.config import Settings


def init_sentry(settings: Settings) -> bool:
    """Initialise Sentry only when SENTRY_DSN is set. Returns whether it did."""
    if settings.sentry_dsn is None:
        return False
    sentry_sdk.init(
        dsn=settings.sentry_dsn.get_secret_value(),
        environment=settings.env,
        # No user info, request bodies or local variables: they can hold phone
        # numbers, OTPs and tokens, which must never leave the app.
        data_collection={"user_info": False, "http_bodies": [], "stack_frame_variables": False},
        # Unhandled exceptions are sent explicitly by RequestContextMiddleware;
        # log lines are kept only as breadcrumbs so errors are not reported twice.
        integrations=[LoggingIntegration(level=logging.INFO, event_level=None)],
    )
    return True
