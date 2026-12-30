import json
import os
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _export(env: dict[str, str]) -> str:
    result = subprocess.run(
        [sys.executable, "-m", "app.openapi_export"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    return result.stdout


def test_export_prints_the_api_schema() -> None:
    schema = json.loads(_export({"PATH": os.environ.get("PATH", "")}))

    assert schema["openapi"].startswith("3.")
    assert "/api/v1/auth/refresh" in schema["paths"]
    assert "ErrorResponse" in schema["components"]["schemas"]


def test_nothing_in_the_api_is_about_insurance() -> None:
    schema = _export({"PATH": os.environ.get("PATH", "")}).lower()

    assert "insur" not in schema  # insurance, insured, insurer


def test_export_ignores_the_callers_settings() -> None:
    clean = _export({"PATH": os.environ.get("PATH", "")})
    # Settings that would change the app or stop it starting must not leak in.
    hostile = {
        **os.environ,
        "ENV": "prod",
        "GOOGLE_AUTH_PROVIDER": "not-a-provider",
        "CORS_ORIGINS": "https://example.invalid",
    }

    assert _export(hostile) == clean
