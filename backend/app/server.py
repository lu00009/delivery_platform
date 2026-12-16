"""Start the API under uvicorn: ``python -m app.server [--reload]``.

Dev (infra/docker-compose.dev.yml) and the production image both start the API
through here, so both trust ``X-Forwarded-For`` only from ``TRUSTED_PROXY_IPS``
(validated by ``Settings``; never ``*``). uvicorn's proxy-headers middleware then
sets ``request.client`` to the real client address; the app reads it only
through ``app.core.client_ip.get_client_ip`` and never parses the header itself.
"""

import argparse
from typing import Any

import uvicorn

from app.core.config import Settings, load_settings_or_exit

APP = "app.main:app"


def uvicorn_options(settings: Settings) -> dict[str, Any]:
    """Proxy-header options for ``uvicorn.run`` (its ``FORWARDED_ALLOW_IPS``)."""
    return {"proxy_headers": True, "forwarded_allow_ips": list(settings.trusted_proxy_ips)}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.server")
    parser.add_argument("--host", default="0.0.0.0")  # noqa: S104 - inside the container
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true", help="Reload on code changes (dev).")
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    settings = load_settings_or_exit("api")
    uvicorn.run(
        APP, host=args.host, port=args.port, reload=args.reload, **uvicorn_options(settings)
    )


if __name__ == "__main__":
    main()
