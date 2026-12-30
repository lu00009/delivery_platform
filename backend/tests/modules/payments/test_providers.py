"""Money conversion, webhook signatures and the Chapa adapter against mocked HTTP (respx)."""

import json
import uuid
from urllib.parse import parse_qs

import httpx
import pytest
import respx

from app.modules.payments.errors import PaymentProviderError
from app.modules.payments.models import Payment, PaymentProviderName, PaymentStatus, RefundStatus
from app.modules.payments.providers import (
    ChapaProvider,
    FakeOutcome,
    FakeProvider,
    RefundResult,
    VerifiedStatus,
    etb_to_santim,
    match_chapa_signature,
    santim_to_etb,
)
from app.modules.users.models import User, UserRole
from tests.modules.payments.helpers import CHAPA_BASE, WEBHOOK_SECRET, sign

TX_REF = "DP-0193a1b2c3d4e5f60718293a4b5c6d7e"


GROUP_ID = uuid.UUID("0193a1b2-c3d4-7e5f-8071-8293a4b5c6d7")


def _payment(amount_santim: int = 46_050) -> Payment:
    return Payment(
        checkout_group_id=GROUP_ID,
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


@pytest.mark.parametrize("header", ["x-chapa-signature", "chapa-signature"])
def test_signature_may_hash_the_body_or_the_secret_in_either_header(header: str) -> None:
    body = b'{"tx_ref":"x"}'
    of_secret = sign(WEBHOOK_SECRET.encode())

    def match(value: str) -> str | None:
        return match_chapa_signature(WEBHOOK_SECRET, body, {header: value})

    assert match(sign(body)) == f"{header}:body"
    assert match(sign(body).upper()) == f"{header}:body"
    assert match(of_secret) == f"{header}:secret"
    assert match(sign(b"other")) is None
    assert match(sign(body, "another-secret")) is None
    assert match("") is None


def test_one_valid_signature_header_is_enough() -> None:
    body = b"{}"
    headers = {"x-chapa-signature": "wrong", "chapa-signature": sign(body)}
    assert match_chapa_signature(WEBHOOK_SECRET, body, headers) == "chapa-signature:body"
    assert match_chapa_signature(WEBHOOK_SECRET, body, {}) is None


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
    assert sent["meta"] == {"checkout_group_id": str(GROUP_ID)}
    assert len(sent["customization"]["title"]) <= 16


@respx.mock
@pytest.mark.parametrize("phone", [None, "+25191122334", "+251111223344", "0911223344"])
async def test_chapa_initialize_omits_what_is_unknown_or_invalid(
    chapa: ChapaProvider, phone: str | None
) -> None:
    route = respx.post(f"{CHAPA_BASE}/transaction/initialize").respond(
        200, json={"status": "success", "data": {"checkout_url": "https://checkout.chapa.co/x"}}
    )
    customer = User(phone=phone, full_name=None, email="a" * 50 + "@example.com")

    await chapa.initialize(_payment(), customer)

    sent = json.loads(route.calls.last.request.content)
    assert not {"phone_number", "first_name", "last_name", "email"} & sent.keys()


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
        ("failed/cancelled", VerifiedStatus.FAILED),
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


@respx.mock
async def test_chapa_verify_opened_but_unpaid_is_pending(chapa: ChapaProvider) -> None:
    respx.get(f"{CHAPA_BASE}/transaction/verify/{TX_REF}").respond(
        404, json={"message": "Payment not paid yet", "status": None, "data": None}
    )
    assert (await chapa.verify(TX_REF)).status == VerifiedStatus.PENDING


@respx.mock
async def test_chapa_verify_refuses_test_money_with_a_live_key() -> None:
    live = ChapaProvider(
        base_url=CHAPA_BASE,
        secret_key="CHASECK-not-a-real-key",
        return_url="https://app.test",
        callback_url="https://api.test",
    )
    respx.get(f"{CHAPA_BASE}/transaction/verify/{TX_REF}").respond(
        200, json=_verify_body(mode="test")
    )
    with pytest.raises(PaymentProviderError):
        await live.verify(TX_REF)


REFUND_URL = f"{CHAPA_BASE}/refund/APfu4bAbF9Wn"
REF_ID = "MERC-DIS-REF-s223VGvQFJk"


async def _refund(chapa: ChapaProvider, amount_santim: int = 15_550) -> RefundResult:
    payment = _payment()
    payment.provider_reference = "APfu4bAbF9Wn"
    return await chapa.refund(payment, amount_santim, reference="RF-1", reason="Out of stock")


@respx.mock
async def test_chapa_refund_sends_the_amount_and_our_reference(chapa: ChapaProvider) -> None:
    route = respx.post(REFUND_URL).respond(
        200,
        json={
            "message": "Refund initiated successfully. Processing time: 1-3 business days",
            "status": "success",
            "data": {"ref": REF_ID, "status": "Refund Initiated", "amount": "155.50"},
        },
    )

    result = await _refund(chapa)

    assert parse_qs(route.calls.last.request.content.decode()) == {
        "amount": ["155.50"],
        "reason": ["Out of stock"],
        "reference": ["RF-1"],
    }
    assert result.status == RefundStatus.REQUESTED
    assert (result.provider_reference, result.provider_status) == (REF_ID, "initiated")


@respx.mock
async def test_chapa_refund_refusal_is_a_failure(chapa: ChapaProvider) -> None:
    respx.post(REFUND_URL).respond(
        400, json={"message": "Insufficient Balance", "status": "failed", "data": None}
    )
    result = await _refund(chapa)
    assert result.status == RefundStatus.FAILED
    assert result.failure_reason is not None and "Insufficient Balance" in result.failure_reason


@respx.mock
@pytest.mark.parametrize("answer", [httpx.Response(502), httpx.ReadTimeout("slow")])
async def test_chapa_refund_without_an_answer_is_not_retried(
    chapa: ChapaProvider, answer: httpx.Response | Exception
) -> None:
    route = respx.post(REFUND_URL).mock(side_effect=[answer])
    with pytest.raises(PaymentProviderError):
        await _refund(chapa)
    assert route.call_count == 1


@respx.mock
@pytest.mark.parametrize(
    ("chapa_status", "expected"),
    [
        ("initiated", RefundStatus.REQUESTED),
        ("processing", RefundStatus.REQUESTED),
        ("refunded", RefundStatus.PROCESSED),
        ("reversed", RefundStatus.FAILED),
        ("something-new", RefundStatus.REQUESTED),
    ],
)
async def test_chapa_verify_refund_statuses(
    chapa: ChapaProvider, chapa_status: str, expected: RefundStatus
) -> None:
    respx.get(f"{CHAPA_BASE}/refund/{REF_ID}/verify").respond(
        200, json={"status": "success", "data": {"ref_id": REF_ID, "status": chapa_status}}
    )
    result = await chapa.verify_refund(REF_ID)
    assert (result.status, result.provider_status) == (expected, chapa_status)
    assert result.provider_reference == REF_ID


@respx.mock
async def test_chapa_verify_refund_error_is_a_provider_error(chapa: ChapaProvider) -> None:
    respx.get(f"{CHAPA_BASE}/refund/{REF_ID}/verify").respond(404, json={"status": "failed"})
    with pytest.raises(PaymentProviderError):
        await chapa.verify_refund(REF_ID)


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
