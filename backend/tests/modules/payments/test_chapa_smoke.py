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

REF_ID = "MERC-DIS-REF-1"


def _mock_chapa(*, amount: str = "10.00", refund_status: str = "initiated") -> respx.Route:
    respx.post(f"{CHAPA_BASE}/transaction/initialize").respond(
        200, json={"status": "success", "data": {"checkout_url": "https://checkout.chapa.co/x"}}
    )
    answers = iter([Response(404, json={"message": "Payment not paid yet", "data": None})])

    def verify(request: Request) -> Response:
        tx_ref = request.url.path.rsplit("/", 1)[-1]
        paid = {
            "status": "success",
            "amount": amount,
            "currency": "ETB",
            "tx_ref": tx_ref,
            "reference": "APsmoke",
            "mode": "test",
        }
        return next(answers, Response(200, json={"status": "success", "data": paid}))

    respx.get(url__regex=rf"{re.escape(CHAPA_BASE)}/transaction/verify/.+").mock(side_effect=verify)
    respx.get(f"{CHAPA_BASE}/refund/{REF_ID}/verify").respond(
        200, json={"status": "success", "data": {"ref_id": REF_ID, "status": refund_status}}
    )
    return respx.post(f"{CHAPA_BASE}/refund/APsmoke").respond(
        200, json={"status": "success", "data": {"ref": REF_ID, "status": "Refund Initiated"}}
    )


@respx.mock
async def test_smoke_pays_verifies_and_refunds(
    chapa: ChapaProvider, capsys: pytest.CaptureFixture[str]
) -> None:
    refund = _mock_chapa()
    assert await run_chapa_smoke(chapa, wait_seconds=5, poll_seconds=0) == 0
    out = capsys.readouterr().out
    assert "https://checkout.chapa.co/x" in out
    assert "succeeded, 10.00 ETB, reference APsmoke" in out
    assert "verified: initiated" in out
    assert refund.call_count == 1


@respx.mock
async def test_smoke_fails_on_a_wrong_amount_without_refunding(chapa: ChapaProvider) -> None:
    refund = _mock_chapa(amount="9.99")
    assert await run_chapa_smoke(chapa, wait_seconds=5, poll_seconds=0) == 1
    assert refund.call_count == 0


@respx.mock
async def test_smoke_fails_on_a_reversed_refund(chapa: ChapaProvider) -> None:
    _mock_chapa(refund_status="reversed")
    assert await run_chapa_smoke(chapa, wait_seconds=5, poll_seconds=0) == 1


@respx.mock
async def test_smoke_gives_up_when_nobody_pays(chapa: ChapaProvider) -> None:
    refund = _mock_chapa()
    assert await run_chapa_smoke(chapa, wait_seconds=0, poll_seconds=0) == 1
    assert refund.call_count == 0


@pytest.mark.parametrize("key", [None, "CHASECK-live"])
def test_smoke_refuses_a_missing_or_live_key(settings: Settings, key: str | None) -> None:
    secret = SecretStr(key) if key else None
    with pytest.raises(SystemExit, match="test CHAPA_SECRET_KEY"):
        chapa_smoke_provider(settings.model_copy(update={"chapa_secret_key": secret}))


def test_smoke_command_exists() -> None:
    assert build_parser().parse_args(["chapa-smoke"]).wait_seconds == 600
