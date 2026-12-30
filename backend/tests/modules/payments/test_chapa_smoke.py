"""``python -m app.cli chapa-smoke`` against a mocked Chapa (respx)."""

import re

import pytest
import respx
from httpx import Request, Response
from pydantic import SecretStr

from app.cli import build_parser, chapa_smoke_provider, run_chapa_smoke
from app.core.config import Settings
from app.modules.payments.providers import ChapaProvider
from tests.modules.payments.helpers import CHAPA_BASE

REF_ID = "REF1766492180842"
NOT_FOUND = {"status": "error", "message": "Payment not found", "error": {"code": "NOT_FOUND"}}


def _mock_chapa(*, amount: int = 1025, refund_status: str = "PENDING") -> respx.Route:
    respx.post(f"{CHAPA_BASE}/payments/hosted").respond(
        200, json={"status": "success", "data": {"checkout_url": "https://checkout.test/CHsmoke"}}
    )
    answers = iter([Response(404, json=NOT_FOUND)])

    def verify(request: Request) -> Response:
        paid = {
            "status": "SUCCESS",
            "amount": amount,
            "currency": "ETB",
            "service_fee": 25,
            "merchant_reference": request.url.path.split("/")[-2],
            "chapa_reference": "CHsmoke",
        }
        return next(answers, Response(200, json={"status": "success", "data": paid}))

    respx.get(url__regex=rf"{re.escape(CHAPA_BASE)}/payments/.+/verify").mock(side_effect=verify)
    respx.get(f"{CHAPA_BASE}/refunds/{REF_ID}/verify").respond(
        200,
        json={"status": "success", "data": {"chapa_reference": REF_ID, "status": refund_status}},
    )
    return respx.post(f"{CHAPA_BASE}/refunds").respond(
        200, json={"status": "success", "data": {"chapa_reference": REF_ID, "status": "PENDING"}}
    )


@respx.mock
async def test_smoke_pays_verifies_and_refunds(
    chapa: ChapaProvider, capsys: pytest.CaptureFixture[str]
) -> None:
    refund = _mock_chapa()
    assert await run_chapa_smoke(chapa, wait_seconds=5, poll_seconds=0) == 0
    out = capsys.readouterr().out
    assert "https://checkout.test/CHsmoke" in out
    assert "succeeded, 10.25 ETB (Chapa's fee 0.25), reference CHsmoke" in out
    assert "verified: pending" in out
    assert refund.call_count == 1


@respx.mock
async def test_smoke_fails_on_a_wrong_amount_without_refunding(chapa: ChapaProvider) -> None:
    refund = _mock_chapa(amount=999)
    assert await run_chapa_smoke(chapa, wait_seconds=5, poll_seconds=0) == 1
    assert refund.call_count == 0


@respx.mock
async def test_smoke_fails_on_a_failed_refund(chapa: ChapaProvider) -> None:
    _mock_chapa(refund_status="FAILED")
    assert await run_chapa_smoke(chapa, wait_seconds=5, poll_seconds=0) == 1


@respx.mock
async def test_smoke_gives_up_when_nobody_pays(chapa: ChapaProvider) -> None:
    refund = _mock_chapa()
    assert await run_chapa_smoke(chapa, wait_seconds=0, poll_seconds=0) == 1
    assert refund.call_count == 0


@pytest.mark.parametrize("key", [None, "CHAPA_LIVE_PRIV_x", "CHASECK_TEST-v1"])
def test_smoke_refuses_a_missing_or_live_key(settings: Settings, key: str | None) -> None:
    secret = SecretStr(key) if key else None
    with pytest.raises(SystemExit, match="test CHAPA_SECRET_KEY"):
        chapa_smoke_provider(settings.model_copy(update={"chapa_secret_key": secret}))


def test_smoke_command_exists() -> None:
    assert build_parser().parse_args(["chapa-smoke"]).wait_seconds == 600
