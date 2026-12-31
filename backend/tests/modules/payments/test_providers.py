"""Money conversion, webhook signatures and the Chapa adapter against mocked HTTP (respx)."""

import json
import uuid

import httpx
import pytest
import respx

from app.core.config import Settings
from app.db.ids import uuid7
from app.modules.payments.errors import PaymentProviderError
from app.modules.payments.models import Payment, PaymentProviderName, PaymentStatus, RefundStatus
from app.modules.payments.providers import (
    CHAPA_REFERENCE_MAX_LENGTH,
    ChapaProvider,
    FakeOutcome,
    FakeProvider,
    RefundResult,
    VerifiedStatus,
    VerifyResult,
    app_return_url,
    match_chapa_signature,
    santim_to_etb,
    whole_santim,
)
from app.modules.payments.service import new_tx_ref, refund_reference
from app.modules.users.models import User, UserRole
from tests.modules.payments.helpers import CHAPA_BASE, WEBHOOK_SECRET, sign

TX_REF = "DP-0A1B2C3D4E5F6G7H8"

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
        "merchant_reference": TX_REF,
        "status": "SUCCESS",
        "amount": 46_050,
        "currency": "ETB",
        "service_fee": 1_151,
        "chapa_reference": "CHfu4bAbF9Wn",
    }
    fields.update(data)
    return {"message": "Payment verification result", "status": "success", "data": fields}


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


@pytest.mark.parametrize("value", [46_050, "46050", 46_050.0])
def test_whole_santim_accepts_what_chapa_sends(value: object) -> None:
    assert whole_santim(value) == 46_050


@pytest.mark.parametrize(
    "value", [None, "", "abc", "460.5", 460.5, -1, "NaN", "Infinity", True, [1]]
)
def test_whole_santim_refuses_anything_inexact(value: object) -> None:
    assert whole_santim(value) is None


def test_references_fit_chapas_limit_and_differ() -> None:
    ids = [uuid7() for _ in range(2000)]
    for make, prefix in ((new_tx_ref, "DP-"), (refund_reference, "RF-")):
        references = {make(i) for i in ids}
        assert len(references) == len(ids)
        assert all(
            len(r) == CHAPA_REFERENCE_MAX_LENGTH and r.startswith(prefix) for r in references
        )


def test_santim_to_etb_refuses_negative() -> None:
    with pytest.raises(ValueError, match="negative"):
        santim_to_etb(-1)


@pytest.mark.parametrize("header", ["x-chapa-signature", "chapa-signature"])
def test_signature_may_hash_the_body_or_the_secret_in_either_header(header: str) -> None:
    body = b'{"merchant_reference":"x"}'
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
async def test_chapa_initialize_sends_santim_and_the_customer(chapa: ChapaProvider) -> None:
    route = respx.post(f"{CHAPA_BASE}/payments/hosted").respond(
        200,
        json={
            "message": "Payment initiated successfully",
            "status": "success",
            "data": {"checkout_url": "https://checkout.chapa.global/CHabc"},
        },
    )

    result = await chapa.initialize(_payment(), _customer())

    assert result.checkout_url == "https://checkout.chapa.global/CHabc"
    request = route.calls.last.request
    assert request.headers["Authorization"] == "Bearer CHAPA_TEST_PRIV_not-a-real-key"
    assert request.headers["Idempotency-Key"] == TX_REF
    assert json.loads(request.content) == {
        "amount": 46_050,
        "currency": "ETB",
        "merchant_reference": TX_REF,
        "customer": {
            "first_name": "Abebe",
            "last_name": "Kebede Tola",
            "email": "abebe@example.com",
            "phone_number": "+251911223344",
        },
        "return_url": "https://app.test/payments/return",
        "customization": {"title": "Adama Delivery", "description": "Order payment"},
        "meta": {"checkout_group_id": str(GROUP_ID)},
    }


@respx.mock
async def test_chapa_sends_the_apps_customers_back_to_the_app(chapa: ChapaProvider) -> None:
    route = respx.post(f"{CHAPA_BASE}/payments/hosted").respond(
        200,
        json={"status": "success", "data": {"checkout_url": "https://checkout.chapa.global/CHabc"}},
    )

    await chapa.initialize(_payment(), _customer(), to_app=True)

    sent = json.loads(route.calls.last.request.content)
    assert sent["return_url"] == "https://app.test/payments/return/app/dev"


def test_app_return_url_names_the_environment(settings: Settings) -> None:
    def url(**update: object) -> str | None:
        return app_return_url(settings.model_copy(update=update))

    web = "https://web.test/checkout/return"
    assert url(payment_return_url=web, env="staging") == f"{web}/app/staging"
    assert url(payment_return_url=f"{web}/", env="prod") == f"{web}/app/prod"
    assert url(payment_return_url=None) is None


@respx.mock
@pytest.mark.parametrize("phone", [None, "+25191122334", "+251111223344", "0911223344"])
async def test_chapa_initialize_omits_what_is_unknown_or_invalid(
    chapa: ChapaProvider, phone: str | None
) -> None:
    route = respx.post(f"{CHAPA_BASE}/payments/hosted").respond(
        200,
        json={"status": "success", "data": {"checkout_url": "https://checkout.chapa.global/CHabc"}},
    )
    customer = User(phone=phone, full_name=None, email="a" * 50 + "@example.com")

    await chapa.initialize(_payment(), customer)

    sent = json.loads(route.calls.last.request.content)
    assert "customer" not in sent


@respx.mock
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(400, json={"message": "Invalid Currency", "status": "error"}),
        httpx.Response(200, json={"status": "success", "data": {}}),
        httpx.Response(500, text="oops"),
    ],
)
async def test_chapa_initialize_errors_are_not_retried(
    chapa: ChapaProvider, response: httpx.Response
) -> None:
    route = respx.post(f"{CHAPA_BASE}/payments/hosted").mock(return_value=response)
    with pytest.raises(PaymentProviderError):
        await chapa.initialize(_payment(), _customer())
    assert route.call_count == 1


@respx.mock
async def test_chapa_initialize_timeout_is_a_provider_error(chapa: ChapaProvider) -> None:
    respx.post(f"{CHAPA_BASE}/payments/hosted").mock(side_effect=httpx.ConnectTimeout("slow"))
    with pytest.raises(PaymentProviderError):
        await chapa.initialize(_payment(), _customer())


@respx.mock
async def test_chapa_verify_success(chapa: ChapaProvider) -> None:
    respx.get(f"{CHAPA_BASE}/payments/{TX_REF}/verify").respond(200, json=_verify_body())

    result = await chapa.verify(TX_REF)

    assert result.status == VerifiedStatus.SUCCEEDED
    assert result.amount_santim == 46_050
    assert result.currency == "ETB"
    assert result.fee_santim == 1_151
    assert result.provider_reference == "CHfu4bAbF9Wn"


@pytest.mark.parametrize(
    ("amount", "fee", "currency", "paid"),
    [
        (1000, None, "ETB", True),
        (1000, 25, "ETB", True),  # we pay the fee
        (1025, 25, "ETB", True),  # the customer pays it, as a real test payment showed
        (1025, None, "ETB", False),
        (1026, 25, "ETB", False),
        (1001, 25, "ETB", False),
        (975, 25, "ETB", False),
        (None, 25, "ETB", False),
        (1000, None, "USD", False),
    ],
)
def test_only_the_exact_amount_or_that_plus_the_fee_pays(
    amount: int | None, fee: int | None, currency: str, paid: bool
) -> None:
    result = VerifyResult(
        VerifiedStatus.SUCCEEDED, amount_santim=amount, fee_santim=fee, currency=currency
    )
    assert result.pays(1000) is paid


@respx.mock
@pytest.mark.parametrize(
    ("chapa_status", "expected"),
    [
        ("PENDING", VerifiedStatus.PENDING),
        ("AUTH_NEEDED", VerifiedStatus.PENDING),
        ("INCOMPLETE", VerifiedStatus.PENDING),
        ("FAILED", VerifiedStatus.FAILED),
        ("CANCELLED", VerifiedStatus.FAILED),
        ("BLOCKED", VerifiedStatus.FAILED),
        ("SOMETHING_NEW", VerifiedStatus.PENDING),
    ],
)
async def test_chapa_verify_statuses(
    chapa: ChapaProvider, chapa_status: str, expected: VerifiedStatus
) -> None:
    respx.get(f"{CHAPA_BASE}/payments/{TX_REF}/verify").respond(
        200, json=_verify_body(status=chapa_status)
    )
    assert (await chapa.verify(TX_REF)).status == expected


@respx.mock
async def test_chapa_verify_unknown_transaction_is_not_found(chapa: ChapaProvider) -> None:
    respx.get(f"{CHAPA_BASE}/payments/{TX_REF}/verify").respond(
        404,
        json={"status": "error", "message": "Payment not found", "error": {"code": "NOT_FOUND"}},
    )
    assert (await chapa.verify(TX_REF)).status == VerifiedStatus.NOT_FOUND


@respx.mock
async def test_chapa_verify_retries_server_errors(chapa: ChapaProvider) -> None:
    route = respx.get(f"{CHAPA_BASE}/payments/{TX_REF}/verify").mock(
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
    route = respx.get(f"{CHAPA_BASE}/payments/{TX_REF}/verify").respond(503)
    with pytest.raises(PaymentProviderError):
        await chapa.verify(TX_REF)
    assert route.call_count == 3


@respx.mock
async def test_chapa_verify_refuses_another_transactions_result(chapa: ChapaProvider) -> None:
    respx.get(f"{CHAPA_BASE}/payments/{TX_REF}/verify").respond(
        200, json=_verify_body(merchant_reference="DP-someone-else")
    )
    with pytest.raises(PaymentProviderError):
        await chapa.verify(TX_REF)


@respx.mock
async def test_chapa_verify_with_a_refused_key_says_nothing_about_the_payment(
    chapa: ChapaProvider,
) -> None:
    respx.get(f"{CHAPA_BASE}/payments/{TX_REF}/verify").respond(
        403, json={"status": "error", "error": {"code": "INVALID_VALUE"}}
    )
    with pytest.raises(PaymentProviderError):
        await chapa.verify(TX_REF)


REFUNDS_URL = f"{CHAPA_BASE}/refunds"
REF_ID = "REF1766492180842"


def _refund_body(status: str = "PENDING") -> dict[str, object]:
    return {"status": "success", "data": {"chapa_reference": REF_ID, "status": status}}


async def _refund(chapa: ChapaProvider, amount_santim: int = 15_550) -> RefundResult:
    payment = _payment()
    payment.provider_reference = "CHfu4bAbF9Wn"
    return await chapa.refund(payment, amount_santim, reference="RF-1", reason="Out of stock")


@respx.mock
async def test_chapa_refund_sends_the_amount_and_our_reference(chapa: ChapaProvider) -> None:
    route = respx.post(REFUNDS_URL).respond(200, json=_refund_body())

    result = await _refund(chapa)

    request = route.calls.last.request
    assert request.headers["Idempotency-Key"] == "RF-1"
    assert json.loads(request.content) == {
        "payment_reference": "CHfu4bAbF9Wn",
        "merchant_reference": "RF-1",
        "amount": 15_550,
        "reason": "Out of stock",
    }
    assert result.status == RefundStatus.REQUESTED
    assert (result.provider_reference, result.provider_status) == (REF_ID, "pending")


@respx.mock
async def test_chapa_refund_refusal_is_a_failure(chapa: ChapaProvider) -> None:
    route = respx.post(REFUNDS_URL).respond(
        400, json={"message": "Insufficient balance", "status": "error"}
    )
    result = await _refund(chapa)
    assert result.status == RefundStatus.FAILED
    assert result.failure_reason is not None and "Insufficient balance" in result.failure_reason
    assert route.call_count == 1


@respx.mock
async def test_chapa_refund_is_retried_with_the_same_key(chapa: ChapaProvider) -> None:
    route = respx.post(REFUNDS_URL).mock(
        side_effect=[
            httpx.ReadTimeout("slow"),
            httpx.Response(502),
            httpx.Response(200, json=_refund_body()),
        ]
    )
    assert (await _refund(chapa)).provider_reference == REF_ID
    assert [c.request.headers["Idempotency-Key"] for c in route.calls] == ["RF-1"] * 3


@respx.mock
async def test_chapa_refusal_after_a_lost_answer_is_unclear(chapa: ChapaProvider) -> None:
    # "Already refunded" here may be about our own first attempt.
    respx.post(REFUNDS_URL).mock(
        side_effect=[
            httpx.ReadTimeout("slow"),
            httpx.Response(409, json={"status": "error", "message": "Already refunded"}),
        ]
    )
    with pytest.raises(PaymentProviderError):
        await _refund(chapa)


@respx.mock
@pytest.mark.parametrize(
    ("chapa_status", "expected"),
    [
        ("PENDING", RefundStatus.REQUESTED),
        ("SUCCESS", RefundStatus.PROCESSED),
        ("FAILED", RefundStatus.FAILED),
        ("SOMETHING_NEW", RefundStatus.REQUESTED),
    ],
)
async def test_chapa_verify_refund_statuses(
    chapa: ChapaProvider, chapa_status: str, expected: RefundStatus
) -> None:
    respx.get(f"{REFUNDS_URL}/{REF_ID}/verify").respond(200, json=_refund_body(chapa_status))
    result = await chapa.verify_refund(REF_ID)
    assert (result.status, result.provider_status) == (expected, chapa_status.lower())
    assert result.provider_reference == REF_ID


@respx.mock
async def test_chapa_verify_refund_error_is_a_provider_error(chapa: ChapaProvider) -> None:
    respx.get(f"{REFUNDS_URL}/{REF_ID}/verify").respond(404, json={"status": "error"})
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
