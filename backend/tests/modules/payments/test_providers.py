"""Money conversion, webhook signatures and the Chapa adapter against mocked HTTP (respx)."""

import json

import httpx
import pytest
import respx

from app.modules.payments.errors import PaymentProviderError
from app.modules.payments.models import Payment, PaymentProviderName, PaymentStatus, RefundStatus
from app.modules.payments.providers import (
    ChapaProvider,
    FakeOutcome,
    FakeProvider,
    VerifiedStatus,
    chapa_signature_valid,
    etb_to_santim,
    santim_to_etb,
)
from app.modules.users.models import User, UserRole
from tests.modules.payments.helpers import CHAPA_BASE, WEBHOOK_SECRET, sign

TX_REF = "DP-0193a1b2c3d4e5f60718293a4b5c6d7e"


def _payment(amount_santim: int = 46_050) -> Payment:
    return Payment(
        tx_ref=TX_REF,
        provider=PaymentProviderName.CHAPA,
        amount_santim=amount_santim,
        currency="ETB",
        status=PaymentStatus.INITIATED,
    )


def _customer() -> User:
    return User(
        phone="+251911223344",
        full_name="Abebe Kebede Tola",
        email="abebe@example.com",
        role=UserRole.CUSTOMER,
    )


def _verify_body(**data: object) -> dict[str, object]:
    fields: dict[str, object] = {
        "tx_ref": TX_REF,
        "status": "success",
        "amount": "460.50",
        "currency": "ETB",
        "reference": "APfu4bAbF9Wn",
    }
    fields.update(data)
    return {"message": "Payment details", "status": "success", "data": fields}


@pytest.mark.parametrize(
    ("santim", "etb"),
    [
        (0, "0.00"),
        (1, "0.01"),
        (99, "0.99"),
        (100, "1.00"),
        (46_050, "460.50"),
        (10**12, "10000000000.00"),
    ],
)
def test_santim_to_etb_is_exact(santim: int, etb: str) -> None:
    assert santim_to_etb(santim) == etb
    assert etb_to_santim(etb) == santim


@pytest.mark.parametrize(
    ("value", "santim"),
    [(460.5, 46_050), (460, 46_000), ("460.5", 46_050), ("0.10", 10), (0.1, 10)],
)
def test_etb_to_santim_accepts_provider_formats(value: object, santim: int) -> None:
    assert etb_to_santim(value) == santim


@pytest.mark.parametrize("value", [None, "", "abc", "1.005", -1, "NaN", "Infinity", True, [1]])
def test_etb_to_santim_refuses_anything_inexact(value: object) -> None:
    assert etb_to_santim(value) is None


def test_santim_to_etb_refuses_negative() -> None:
    with pytest.raises(ValueError, match="negative"):
        santim_to_etb(-1)


def test_signature_is_hmac_sha256_of_the_body() -> None:
    body = b'{"tx_ref":"x"}'
    assert chapa_signature_valid(WEBHOOK_SECRET, body, {"x-chapa-signature": sign(body)})
    assert chapa_signature_valid(WEBHOOK_SECRET, body, {"chapa-signature": sign(body).upper()})
    assert not chapa_signature_valid(WEBHOOK_SECRET, body, {"x-chapa-signature": sign(b"other")})
    assert not chapa_signature_valid(WEBHOOK_SECRET, body, {"x-chapa-signature": sign(body, "k")})
    assert not chapa_signature_valid(WEBHOOK_SECRET, body, {})


@respx.mock
async def test_chapa_initialize_sends_etb_with_two_decimals(chapa: ChapaProvider) -> None:
    route = respx.post(f"{CHAPA_BASE}/transaction/initialize").respond(
        200,
        json={
            "message": "Hosted Link",
            "status": "success",
            "data": {"checkout_url": "https://checkout.chapa.co/checkout/payment/abc"},
        },
    )

    result = await chapa.initialize(_payment(), _customer())

    assert result.checkout_url == "https://checkout.chapa.co/checkout/payment/abc"
    request = route.calls.last.request
    assert request.headers["Authorization"] == "Bearer CHASECK_TEST-not-a-real-key"
    sent = json.loads(request.content)
    assert sent["amount"] == "460.50"
    assert sent["currency"] == "ETB"
    assert sent["tx_ref"] == TX_REF
    assert sent["return_url"] == "https://app.test/payments/return"
    assert sent["callback_url"] == "https://api.test/api/v1/payments/callbacks/chapa"
    assert (sent["first_name"], sent["last_name"]) == ("Abebe", "Kebede Tola")
    assert sent["phone_number"] == "0911223344"
    assert sent["email"] == "abebe@example.com"


@respx.mock
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(400, json={"message": "Invalid currency", "status": "failed"}),
        httpx.Response(200, json={"status": "success", "data": {}}),
        httpx.Response(500, text="oops"),
    ],
)
async def test_chapa_initialize_errors_are_not_retried(
    chapa: ChapaProvider, response: httpx.Response
) -> None:
    route = respx.post(f"{CHAPA_BASE}/transaction/initialize").mock(return_value=response)
    with pytest.raises(PaymentProviderError):
        await chapa.initialize(_payment(), _customer())
    assert route.call_count == 1


@respx.mock
async def test_chapa_initialize_timeout_is_a_provider_error(chapa: ChapaProvider) -> None:
    respx.post(f"{CHAPA_BASE}/transaction/initialize").mock(
        side_effect=httpx.ConnectTimeout("slow")
    )
    with pytest.raises(PaymentProviderError):
        await chapa.initialize(_payment(), _customer())


@respx.mock
async def test_chapa_verify_success(chapa: ChapaProvider) -> None:
    respx.get(f"{CHAPA_BASE}/transaction/verify/{TX_REF}").respond(200, json=_verify_body())

    result = await chapa.verify(TX_REF)

    assert result.status == VerifiedStatus.SUCCEEDED
    assert result.amount_santim == 46_050
    assert result.currency == "ETB"
    assert result.provider_reference == "APfu4bAbF9Wn"


@respx.mock
@pytest.mark.parametrize(
    ("chapa_status", "expected"),
    [
        ("pending", VerifiedStatus.PENDING),
        ("failed", VerifiedStatus.FAILED),
        ("something-new", VerifiedStatus.PENDING),
    ],
)
async def test_chapa_verify_statuses(
    chapa: ChapaProvider, chapa_status: str, expected: VerifiedStatus
) -> None:
    respx.get(f"{CHAPA_BASE}/transaction/verify/{TX_REF}").respond(
        200, json=_verify_body(status=chapa_status)
    )
    assert (await chapa.verify(TX_REF)).status == expected


@respx.mock
async def test_chapa_verify_unknown_transaction_is_not_found(chapa: ChapaProvider) -> None:
    respx.get(f"{CHAPA_BASE}/transaction/verify/{TX_REF}").respond(
        404,
        json={"message": "Invalid transaction or Transaction not found", "status": "failed"},
    )
    assert (await chapa.verify(TX_REF)).status == VerifiedStatus.NOT_FOUND


@respx.mock
async def test_chapa_verify_retries_server_errors(chapa: ChapaProvider) -> None:
    route = respx.get(f"{CHAPA_BASE}/transaction/verify/{TX_REF}").mock(
        side_effect=[
            httpx.Response(502),
            httpx.ConnectError("down"),
            httpx.Response(200, json=_verify_body()),
        ]
    )
    assert (await chapa.verify(TX_REF)).status == VerifiedStatus.SUCCEEDED
    assert route.call_count == 3


@respx.mock
async def test_chapa_verify_gives_up_after_three_attempts(chapa: ChapaProvider) -> None:
    route = respx.get(f"{CHAPA_BASE}/transaction/verify/{TX_REF}").respond(503)
    with pytest.raises(PaymentProviderError):
        await chapa.verify(TX_REF)
    assert route.call_count == 3


@respx.mock
async def test_chapa_verify_refuses_another_transactions_result(chapa: ChapaProvider) -> None:
    respx.get(f"{CHAPA_BASE}/transaction/verify/{TX_REF}").respond(
        200, json=_verify_body(tx_ref="DP-someone-else")
    )
    with pytest.raises(PaymentProviderError):
        await chapa.verify(TX_REF)


async def test_chapa_refund_is_manual(chapa: ChapaProvider) -> None:
    result = await chapa.refund(_payment(), 100)
    assert result.status == RefundStatus.MANUAL_REQUIRED


async def test_fake_provider_round_trip(fake: FakeProvider) -> None:
    payment = _payment()
    assert (await fake.verify(TX_REF)).status == VerifiedStatus.NOT_FOUND
    init = await fake.initialize(payment, _customer())
    assert init.checkout_url == f"http://api.test/api/v1/payments/fake/{TX_REF}"
    assert (await fake.verify(TX_REF)).status == VerifiedStatus.PENDING

    await fake.complete(TX_REF, FakeOutcome.SUCCESS)
    result = await fake.verify(TX_REF)
    assert (result.status, result.amount_santim) == (VerifiedStatus.SUCCEEDED, 46_050)

    await fake.complete(TX_REF, FakeOutcome.FAILED, amount_santim=1)
    result = await fake.verify(TX_REF)
    assert (result.status, result.amount_santim) == (VerifiedStatus.FAILED, 1)
