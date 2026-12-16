"""Print the API's OpenAPI schema as JSON.

``web/packages/api-client`` generates its TypeScript types from this output
(``pnpm gen:api`` in ``web/``). Run from ``backend/``::

    python -m app.openapi_export > openapi.json

The schema does not depend on configuration, so the command replaces the
environment with fixed placeholder settings: it needs no database, Redis or
real secret, and gives the same output on every machine.
"""

import json
import os
import sys
from typing import Any

# Placeholders only: nothing is connected to, and none of these is a real secret.
_PLACEHOLDER_ENV = {
    "ENV": "dev",
    "DEBUG": "false",
    "DATABASE_URL": "postgresql+asyncpg://openapi:openapi@localhost:5432/openapi",
    "REDIS_URL": "redis://localhost:6379/0",
    "CELERY_BROKER_URL": "redis://localhost:6379/1",
    "CELERY_RESULT_BACKEND": "redis://localhost:6379/2",
    "JWT_ACCESS_SECRET": "openapi-export-placeholder-access-000000000",
    "JWT_REFRESH_SECRET": "openapi-export-placeholder-refresh-00000000",
    "OTP_HASH_SECRET": "openapi-export-placeholder-otp-hash-0000000",
    "S3_REGION": "us-east-1",
    "S3_ACCESS_KEY_ID": "openapi-export",
    "S3_SECRET_ACCESS_KEY": "openapi-export-placeholder",
    "S3_PUBLIC_BUCKET": "public-media",
    "S3_PRIVATE_BUCKET": "private-docs",
    "SENTRY_DSN": "",
}


def build_schema() -> dict[str, Any]:
    """The OpenAPI document of the app as configured in this process."""
    # Imported here, not at the top: importing app.main reads the settings.
    from app.main import create_app

    return create_app().openapi()


def render(schema: dict[str, Any]) -> str:
    """Stable JSON text: 2-space indent, UTF-8, trailing newline."""
    return json.dumps(schema, indent=2, ensure_ascii=False) + "\n"


def use_placeholder_settings() -> None:
    """Drop every setting the app reads from the environment, then set the placeholders.

    A developer's .env (or CI's environment) then cannot change the output.
    """
    from app.core.config import Settings

    for field in Settings.model_fields:
        os.environ.pop(field.upper(), None)
    os.environ.update(_PLACEHOLDER_ENV)


def main() -> int:
    use_placeholder_settings()
    sys.stdout.write(render(build_schema()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
