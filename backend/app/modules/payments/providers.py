"""Payment provider adapters, selected by ``PAYMENT_PROVIDER``.

    initialize(payment, customer) -> InitResult   # the hosted checkout URL
    verify(tx_ref) -> VerifyResult                # the provider's word on the payment
    refund(payment, amount_santim, ...) -> RefundResult
    verify_refund(ref_id) -> RefundResult         # the provider's word on the refund

- ``ChapaProvider``: Chapa's hosted checkout and refunds, API v2, as documented
  at docs.chapa.global. docs/payments.md lists what the docs leave open.
  Chapa's amounts are whole cents of a birr: our santim, sent as they are.
- ``FakeProvider`` (dev and tests): the checkout URL is a local page with
  Success / Fail buttons; the outcome is kept in Redis so the API and the
  worker see the same answer. Settings refuse it when ``ENV=prod``.

Every HTTP call times out after ``PROVIDER_TIMEOUT_SECONDS``. The GETs
(``verify``, ``verify_refund``) and Chapa's ``refund``, which carries an
``Idempotency-Key``, are retried with backoff. ``initialize`` is not: a customer
is waiting, and can tap again. Secrets and customer details are never logged.
"""

import asyncio
import hashlib
import hmac
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Any, Protocol
from urllib.parse import quote

import httpx
import structlog
from redis.asyncio import Redis

from app.core.config import Settings
from app.db.ids import uuid7
from app.modules.payments.errors import PaymentProviderError
from app.modules.payments.models import CURRENCY_ETB, Payment, PaymentProviderName, RefundStatus
from app.modules.users.models import User

logger = structlog.get_logger(__name__)

PROVIDER_TIMEOUT_SECONDS = 10.0
VERIFY_ATTEMPTS = 3
VERIFY_BACKOFF_SECONDS = 0.5
REFUND_ATTEMPTS = 3

SANTIM_PER_ETB = 100


class VerifiedStatus(StrEnum):
    SUCCEEDED = "succeeded"
    PENDING = "pending"
    FAILED = "failed"
    # The provider has no such transaction (yet): the customer never opened checkout.
    NOT_FOUND = "not_found"


@dataclass(frozen=True)
class InitResult:
    checkout_url: str
    raw: dict[str, Any]


@dataclass(frozen=True)
class VerifyResult:
    status: VerifiedStatus
    # What the provider says was paid; None when it did not say (or not exactly).
    amount_santim: int | None = None
    currency: str | None = None
    # The provider's own fee. Chapa adds it to the amount when the customer pays it.
    fee_santim: int | None = None
    provider_reference: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    def pays(self, amount_santim: int) -> bool:
        """Whether exactly ``amount_santim`` of ETB was paid, or that plus the provider's fee."""
        return (
            self.currency == CURRENCY_ETB
            and self.amount_santim is not None
            and self.amount_santim in (amount_santim, amount_santim + (self.fee_santim or 0))
        )


@dataclass(frozen=True)
class RefundResult:
    # requested (the provider is working on it), processed, failed or manual_required.
    status: RefundStatus
    # The provider's own reference and state of the refund, e.g. "processing".
    provider_reference: str | None = None
    provider_status: str | None = None
    failure_reason: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


class PaymentProvider(Protocol):
    @property
    def name(self) -> PaymentProviderName: ...

    @property
    def refunds_in_background(self) -> bool:
        """True: refunds are sent by a worker after the request's transaction commits."""
        ...

    async def initialize(
        self, payment: Payment, customer: User, *, to_app: bool = False
    ) -> InitResult:
        """Register the payment with the provider and return its checkout URL. Never retried.

        ``to_app``: the customer pays from the app and goes back there afterwards.
        """
        ...

    async def verify(self, tx_ref: str) -> VerifyResult:
        """Ask the provider for the payment's state. Raise ``PaymentProviderError`` on failure."""
        ...

    async def refund(
        self, payment: Payment, amount_santim: int, *, reference: str, reason: str
    ) -> RefundResult:
        """Refund ``amount_santim`` of the payment, or say it must be done by hand.

        ``reference`` is ours, unique per refund. Raise ``PaymentProviderError``
        when it is unknown whether the refund was accepted.
        """
        ...

    async def verify_refund(self, provider_reference: str) -> RefundResult:
        """Ask for a refund's state. Raise ``PaymentProviderError`` on failure."""
        ...


# ---------------------------------------------------------------------------
# Money


def santim_to_etb(amount_santim: int) -> str:
    """``12345`` -> ``"123.45"``: exact, never through float."""
    if amount_santim < 0:
        raise ValueError("amounts are never negative")
    return f"{amount_santim // SANTIM_PER_ETB}.{amount_santim % SANTIM_PER_ETB:02d}"


def whole_santim(value: object) -> int | None:
    """An amount Chapa sends (``46050``, ``"46050"``) as santim; None unless exact and whole."""
    if value is None or isinstance(value, bool):
        return None
    try:
        santim = Decimal(str(value))
    except InvalidOperation:
        return None
    if not santim.is_finite() or santim < 0 or santim != santim.to_integral_value():
        return None
    return int(santim)


# ---------------------------------------------------------------------------
# Chapa

CHAPA_SIGNATURE_HEADERS = ("x-chapa-signature", "chapa-signature")
CHAPA_TITLE = "Adama Delivery"
CHAPA_DESCRIPTION = "Order payment"
CHAPA_PARCEL_DESCRIPTION = "Parcel payment"
# Chapa's limit on merchant_reference, for payments and refunds.
CHAPA_REFERENCE_MAX_LENGTH = 20
CHAPA_REASON_MAX_LENGTH = 400
# v2 documents no limits for these; v1 had these.
CHAPA_NAME_MAX_LENGTH = 35
CHAPA_EMAIL_MAX_LENGTH = 50

_MOBILE = re.compile(r"\+251[79][0-9]{8}")


def _hmac_hex(secret: str, message: bytes) -> bytes:
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest().encode()


def match_chapa_signature(secret: str, body: bytes, headers: Mapping[str, str]) -> str | None:
    """Which signature proves the call is Chapa's, e.g. ``"x-chapa-signature:body"``; or None.

    ``x-chapa-signature`` holds the HMAC-SHA256 (hex) of the raw ``body`` and
    ``chapa-signature`` that of the secret itself; either is accepted in either
    header. The second does not cover the body: never act on the
    body's word, always ask Chapa. Compared in constant time. ``headers``
    keys must be lower case.
    """
    expected = {
        "body": _hmac_hex(secret, body),
        "secret": _hmac_hex(secret, secret.encode()),
    }
    matched = None
    for header in CHAPA_SIGNATURE_HEADERS:
        given = headers.get(header, "").strip().lower().encode()
        for hashed, digest in expected.items():
            if hmac.compare_digest(given, digest) and matched is None:
                matched = f"{header}:{hashed}"
    return matched


def _customer_fields(customer: User) -> dict[str, str]:
    """The customer details we know and Chapa accepts; the rest is left out."""
    fields: dict[str, str] = {}
    first, *rest = (customer.full_name or "").split() or [""]
    if first:
        fields["first_name"] = first[:CHAPA_NAME_MAX_LENGTH]
    if rest:
        fields["last_name"] = " ".join(rest)[:CHAPA_NAME_MAX_LENGTH].rstrip()
    if customer.email and len(customer.email) <= CHAPA_EMAIL_MAX_LENGTH:
        fields["email"] = customer.email
    if customer.phone and _MOBILE.fullmatch(customer.phone):
        fields["phone_number"] = customer.phone
    return fields


def json_body(response: httpx.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


class ChapaClient:
    """Chapa's API v2 with our key; used for payments and for payouts."""

    def __init__(
        self, *, base_url: str, secret_key: str, backoff_seconds: float = VERIFY_BACKOFF_SECONDS
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._secret_key = secret_key
        self.backoff = backoff_seconds

    def http(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self._base_url,
            timeout=PROVIDER_TIMEOUT_SECONDS,
            headers={"Authorization": f"Bearer {self._secret_key}"},
        )

    async def get(
        self, path: str, *, params: dict[str, str] | None = None, **log: str
    ) -> httpx.Response:
        """GET with retries on network errors and 5xx. Raises ``PaymentProviderError``."""
        async with self.http() as client:
            for attempt in range(1, VERIFY_ATTEMPTS + 1):
                try:
                    response = await client.get(path, params=params)
                except httpx.HTTPError as exc:
                    if attempt == VERIFY_ATTEMPTS:
                        logger.warning("chapa.get_failed", error=type(exc).__name__, **log)
                        raise PaymentProviderError() from exc
                else:
                    if response.status_code < 500 or attempt == VERIFY_ATTEMPTS:
                        return response
                await asyncio.sleep(self.backoff * 2 ** (attempt - 1))
        raise AssertionError("unreachable")  # pragma: no cover


# "Verify Payment" and "Test and live mode" pages, in lower case. "incomplete"
# (timed out or left) stays open here: the customer may still pay, and our own
# timeout closes the payment.
_CHAPA_STATUSES = {
    "success": VerifiedStatus.SUCCEEDED,
    "pending": VerifiedStatus.PENDING,
    "auth_needed": VerifiedStatus.PENDING,
    "incomplete": VerifiedStatus.PENDING,
    "failed": VerifiedStatus.FAILED,
    "cancelled": VerifiedStatus.FAILED,
    "blocked": VerifiedStatus.FAILED,
}

# "Refunds" page, "Refund Lifecycle".
_CHAPA_REFUND_STATUSES = {
    "pending": RefundStatus.REQUESTED,
    "success": RefundStatus.PROCESSED,
    "failed": RefundStatus.FAILED,
}


def chapa_status(data: dict[str, Any]) -> str:
    return str(data.get("status") or "").strip().lower()


class ChapaProvider:
    def __init__(
        self,
        *,
        base_url: str,
        secret_key: str,
        return_url: str | None,
        app_return_url: str | None = None,
        verify_backoff_seconds: float = VERIFY_BACKOFF_SECONDS,
    ) -> None:
        self._chapa = ChapaClient(
            base_url=base_url, secret_key=secret_key, backoff_seconds=verify_backoff_seconds
        )
        self._return_url = return_url
        self._app_return_url = app_return_url

    @property
    def name(self) -> PaymentProviderName:
        return PaymentProviderName.CHAPA

    @property
    def refunds_in_background(self) -> bool:
        return True

    async def initialize(
        self, payment: Payment, customer: User, *, to_app: bool = False
    ) -> InitResult:
        parcel = payment.parcel_id is not None
        target = "parcel_id" if parcel else "checkout_group_id"
        body: dict[str, Any] = {
            "amount": payment.amount_santim,
            "currency": CURRENCY_ETB,
            "merchant_reference": payment.tx_ref,
            "customization": {
                "title": CHAPA_TITLE,
                "description": CHAPA_PARCEL_DESCRIPTION if parcel else CHAPA_DESCRIPTION,
            },
            "meta": {target: str(payment.parcel_id if parcel else payment.checkout_group_id)},
        }
        if details := _customer_fields(customer):
            body["customer"] = details
        if return_url := self._app_return_url if to_app else self._return_url:
            body["return_url"] = return_url
        try:
            async with self._chapa.http() as client:
                response = await client.post(
                    "/payments/hosted", json=body, headers={"Idempotency-Key": payment.tx_ref}
                )
        except httpx.HTTPError as exc:
            logger.warning(
                "chapa.initialize_failed", tx_ref=payment.tx_ref, error=type(exc).__name__
            )
            raise PaymentProviderError() from exc
        data = json_body(response)
        checkout_url = (data.get("data") or {}).get("checkout_url")
        if not response.is_success or data.get("status") != "success" or not checkout_url:
            logger.warning(
                "chapa.initialize_refused",
                tx_ref=payment.tx_ref,
                http_status=response.status_code,
                message=str(data.get("message"))[:200],
            )
            raise PaymentProviderError()
        return InitResult(checkout_url=str(checkout_url), raw=data)

    async def verify(self, tx_ref: str) -> VerifyResult:
        path = f"/payments/{quote(tx_ref, safe='')}/verify"
        response = await self._chapa.get(path, tx_ref=tx_ref)
        body = json_body(response)
        if response.status_code == 404 and (body.get("error") or {}).get("code") == "NOT_FOUND":
            return VerifyResult(status=VerifiedStatus.NOT_FOUND, raw=body)
        data = body.get("data")
        if response.status_code != 200 or not isinstance(data, dict):
            logger.warning("chapa.verify_refused", tx_ref=tx_ref, http_status=response.status_code)
            raise PaymentProviderError()
        # Chapa's docs: older answers misspell the field.
        ours = data.get("merchant_reference") or data.get("merchant_referece")
        if ours not in (None, tx_ref):
            # Never accept another payment's result for this one.
            logger.error("chapa.verify_reference_mismatch", tx_ref=tx_ref)
            raise PaymentProviderError()
        reference = data.get("chapa_reference")
        currency = data.get("currency")
        return VerifyResult(
            status=_CHAPA_STATUSES.get(chapa_status(data), VerifiedStatus.PENDING),
            amount_santim=whole_santim(data.get("amount")),
            currency=str(currency) if currency is not None else None,
            fee_santim=whole_santim(data.get("service_fee")),
            provider_reference=str(reference) if reference else None,
            raw=body,
        )

    async def refund(
        self, payment: Payment, amount_santim: int, *, reference: str, reason: str
    ) -> RefundResult:
        request = {
            "payment_reference": payment.provider_reference or payment.tx_ref,
            "merchant_reference": reference,
            "amount": amount_santim,
            "reason": reason[:CHAPA_REASON_MAX_LENGTH],
        }
        response = await self._post_refund(request, reference)
        body = json_body(response)
        if not response.is_success or body.get("status") != "success":
            message = str(body.get("message"))[:200]
            logger.warning(
                "chapa.refund_refused",
                reference=reference,
                http_status=response.status_code,
                message=message,
            )
            return RefundResult(
                status=RefundStatus.FAILED,
                failure_reason=f"Chapa refused the refund: {message}",
                raw=body,
            )
        data = body.get("data")
        return self._refund_result(body, data if isinstance(data, dict) else {})

    async def _post_refund(self, request: dict[str, Any], reference: str) -> httpx.Response:
        """Send it until Chapa answers clearly, with one ``Idempotency-Key``: refunded once at most.

        A refusal counts only as the first answer: after an unclear one it may
        mean that the earlier attempt went through.
        """
        async with self._chapa.http() as client:
            for attempt in range(1, REFUND_ATTEMPTS + 1):
                if attempt > 1:
                    await asyncio.sleep(self._chapa.backoff * 2 ** (attempt - 2))
                try:
                    response = await client.post(
                        "/refunds", json=request, headers={"Idempotency-Key": reference}
                    )
                except httpx.HTTPError as exc:
                    logger.warning(
                        "chapa.refund_no_answer", reference=reference, error=type(exc).__name__
                    )
                    continue
                if response.status_code < 500 and json_body(response):
                    if response.is_success or attempt == 1:
                        return response
                    break
                logger.warning(
                    "chapa.refund_unclear", reference=reference, http_status=response.status_code
                )
        raise PaymentProviderError()

    async def verify_refund(self, provider_reference: str) -> RefundResult:
        response = await self._chapa.get(
            f"/refunds/{quote(provider_reference, safe='')}/verify", refund=provider_reference
        )
        body = json_body(response)
        data = body.get("data")
        if response.status_code != 200 or not isinstance(data, dict):
            logger.warning(
                "chapa.verify_refund_refused",
                refund=provider_reference,
                http_status=response.status_code,
            )
            raise PaymentProviderError()
        return self._refund_result(body, data)

    @staticmethod
    def _refund_result(body: dict[str, Any], data: dict[str, Any]) -> RefundResult:
        provider_status = chapa_status(data)
        # An unknown status is still in progress: verify asks again.
        status = _CHAPA_REFUND_STATUSES.get(provider_status, RefundStatus.REQUESTED)
        reference = data.get("chapa_reference")
        return RefundResult(
            status=status,
            provider_reference=str(reference) if reference else None,
            provider_status=provider_status or None,
            failure_reason=(
                "Chapa could not complete the refund." if status == RefundStatus.FAILED else None
            ),
            raw=body,
        )


# ---------------------------------------------------------------------------
# Fake

FAKE_KEY_PREFIX = "payments:fake:"
FAKE_TTL_SECONDS = 24 * 3600
FAKE_CHECKOUT_PATH = "/api/v1/payments/fake/"


class FakeOutcome(StrEnum):
    SUCCESS = "success"
    FAILED = "failed"


class FakeProvider:
    """Dev and test provider. The outcome a developer clicks is kept in Redis."""

    def __init__(self, redis: Redis, public_api_base_url: str) -> None:
        self._redis = redis
        self._base_url = public_api_base_url.rstrip("/")

    @property
    def name(self) -> PaymentProviderName:
        return PaymentProviderName.FAKE

    @property
    def refunds_in_background(self) -> bool:
        return False

    @staticmethod
    def _key(tx_ref: str) -> str:
        return FAKE_KEY_PREFIX + tx_ref

    async def _load(self, tx_ref: str) -> dict[str, Any] | None:
        raw = await self._redis.get(self._key(tx_ref))
        if raw is None:
            return None
        stored = json.loads(raw)
        return stored if isinstance(stored, dict) else None

    async def _store(self, tx_ref: str, state: dict[str, Any]) -> None:
        await self._redis.set(self._key(tx_ref), json.dumps(state), ex=FAKE_TTL_SECONDS)

    async def initialize(
        self, payment: Payment, customer: User, *, to_app: bool = False
    ) -> InitResult:
        await self._store(
            payment.tx_ref, {"status": "pending", "amount_santim": payment.amount_santim}
        )
        url = f"{self._base_url}{FAKE_CHECKOUT_PATH}{payment.tx_ref}"
        return InitResult(checkout_url=url, raw={"status": "success", "checkout_url": url})

    async def complete(
        self, tx_ref: str, outcome: FakeOutcome, *, amount_santim: int | None = None
    ) -> None:
        """What a click on Success / Fail does. ``amount_santim`` overrides the paid amount."""
        state = await self._load(tx_ref) or {}
        state["status"] = outcome.value
        if amount_santim is not None:
            state["amount_santim"] = amount_santim
        await self._store(tx_ref, state)

    async def verify(self, tx_ref: str) -> VerifyResult:
        stored = await self._load(tx_ref)
        if stored is None:
            return VerifyResult(status=VerifiedStatus.NOT_FOUND)
        status = str(stored.get("status", "pending"))
        amount = stored.get("amount_santim")
        raw = dict(stored)
        return VerifyResult(
            status={
                "success": VerifiedStatus.SUCCEEDED,
                "failed": VerifiedStatus.FAILED,
            }.get(status, VerifiedStatus.PENDING),
            amount_santim=amount if isinstance(amount, int) else None,
            currency=CURRENCY_ETB,
            provider_reference=f"FAKE-{tx_ref}",
            raw=raw,
        )

    async def refund(
        self, payment: Payment, amount_santim: int, *, reference: str, reason: str
    ) -> RefundResult:
        return RefundResult(
            status=RefundStatus.PROCESSED,
            provider_reference=f"FAKE-REFUND-{uuid7().hex}",
            raw={"status": "success", "amount_santim": amount_santim},
        )

    async def verify_refund(self, provider_reference: str) -> RefundResult:
        return RefundResult(status=RefundStatus.PROCESSED, provider_reference=provider_reference)


def app_return_url(settings: Settings) -> str | None:
    """The website page that opens the customer app of this environment.

    Chapa takes only https:// return URLs, so it cannot open the app itself.
    """
    if not settings.payment_return_url:
        return None
    return f"{settings.payment_return_url.rstrip('/')}/app/{settings.env}"


def build_provider(settings: Settings, redis: Redis) -> PaymentProvider:
    if settings.payment_provider == "chapa":
        # Settings refuse to load like this; kept for the type checker.
        if settings.chapa_secret_key is None:
            raise RuntimeError("Chapa settings are incomplete")
        return ChapaProvider(
            base_url=settings.chapa_base_url,
            secret_key=settings.chapa_secret_key.get_secret_value(),
            return_url=settings.payment_return_url,
            app_return_url=app_return_url(settings),
        )
    return FakeProvider(redis, settings.public_api_base_url)
