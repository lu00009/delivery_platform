"""Access tokens in WebSocket URLs never reach the log."""

import logging

import pytest

from app.core.config import Settings
from app.core.logging import configure_logging


def test_uvicorn_websocket_line_has_its_token_redacted(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    configure_logging(settings)

    # The line uvicorn's WebSocket protocol logs for each handshake.
    logging.getLogger("uvicorn.error").info(
        '%s - "WebSocket %s" [accepted]',
        "127.0.0.1:50000",
        "/ws?token=eyJhbGciOiJIUzI1NiJ9.secret-claims.signature&x=1",
    )

    out = capsys.readouterr().out
    assert "secret-claims" not in out
    assert "/ws?token=[redacted]&x=1" in out
