"""Payment provider adapters, selected by ``PAYMENT_PROVIDER``.

    initialize(payment, customer) -> InitResult   # the hosted checkout URL
    verify(tx_ref) -> VerifyResult                # the provider's word on the payment
    refund(payment, amount_santim, ...) -> RefundResult
    verify_refund(ref_id) -> RefundResult         # the provider's word on the refund

- ``ChapaProvider``: Chapa's hosted checkout and refunds, as documented at
  developer.chapa.co. docs/payments.md lists the fields used and what the
  docs leave open. Amounts are sent in ETB with two decimals, converted from
  santim exactly.
- ``FakeProvider`` (dev and tests): the checkout URL is a local page with
  Success / Fail buttons; the outcome is kept in Redis so the API and the
  worker see the same answer. Settings refuse it when ``ENV=prod``.

Every HTTP call times out after ``PROVIDER_TIMEOUT_SECONDS``. Only the GETs
(``verify``, ``verify_refund``) are retried with backoff; ``initialize`` and
``refund`` are not idempotent and never retried. Secrets and customer details
are never logged.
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

from app.core.config import Settings, is_chapa_test_key
from app.db.ids import uuid7
from app.modules.payments.errors import PaymentProviderError
from app.modules.payments.models import CURRENCY_ETB, Payment, PaymentProviderName, RefundStatus
from app.modules.users.models import User

logger = structlog.get_logger(__name__)

PROVIDER_TIMEOUT_SECONDS = 10.0
VERIFY_ATTEMPTS = 3
VERIFY_BACKOFF_SECONDS = 0.5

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
    provider_reference: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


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

    async def initialize(self, payment: Payment, customer: User) -> InitResult:
        """Register the payment with the provider and return its checkout URL. Never retried."""
        ...

    async def verify(self, tx_ref: str) -> VerifyResult:
        """Ask the provider for the payment's state. Raise ``PaymentProviderError`` on failure."""
        ...

    async def refund(
        self, payment: Payment, amount_santim: int, *, reference: str, reason: str
    ) -> RefundResult:
        """Refund ``amount_santim`` of the payment, or say it must be done by hand.

        ``reference`` is ours, unique per refund. Never retried. Raise
        ``PaymentProviderError`` when it is unknown whether the refund was accepted.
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


def etb_to_santim(value: object) -> int | None:
    """An ETB amount as a provider sends it (``"123.45"``, ``123.45``, ``123``) in santim.

    None when it is missing, not a number, negative or has fractions of a santim.
    """
    if value is None or isinstance(value, bool):
        return None
    try:
        santim = Decimal(str(value)) * SANTIM_PER_ETB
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
# developer.chapa.co, "Error Codes" > "Payment Validation".
CHAPA_NAME_MAX_LENGTH = 35
CHAPA_EMAIL_MAX_LENGTH = 50
CHAPA_REASON_MAX_LENGTH = 100

_LOCAL_MOBILE = re.compile(r"\+251([79][0-9]{8})")


def _hmac_hex(secret: str, message: bytes) -> bytes:
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest().encode()


def match_chapa_signature(secret: str, body: bytes, headers: Mapping[str, str]) -> str | None:
    """Which signature proves the call is Chapa's, e.g. ``"x-chapa-signature:body"``; or None.

    Chapa's docs contradict themselves on what is hashed (docs/payments.md), so
    each header may hold the HMAC-SHA256 (hex) of the raw ``body`` or of the
    secret itself. The second does not cover the body: never act on the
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


def _local_phone(phone: str | None) -> str | None:
    """``+251911223344`` -> ``0911223344``: 10 digits, as Chapa requires. None if it cannot be."""
    match = _LOCAL_MOBILE.fullmatch(phone or "")
    return f"0{match.group(1)}" if match else None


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
    if phone := _local_phone(customer.phone):
        fields["phone_number"] = phone
    return fields


def _json(response: httpx.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


_CHAPA_STATUSES = {
    "success": VerifiedStatus.SUCCEEDED,
    "successful": VerifiedStatus.SUCCEEDED,
    "pending": VerifiedStatus.PENDING,
    "failed": VerifiedStatus.FAILED,
    "cancelled": VerifiedStatus.FAILED,
    "failed/cancelled": VerifiedStatus.FAILED,  # the docs' samples use this literal
}
# The verify endpoint's 404 for a checkout that was opened but not paid.
_CHAPA_NOT_PAID_YET = "payment not paid yet"

# Refund page, "Refund statuses". "reversed": it could not be completed and the
# money is back in our Chapa balance, not with the customer.
_CHAPA_REFUND_STATUSES = {
    "initiated": RefundStatus.REQUESTED,
    "processing": RefundStatus.REQUESTED,
    "refunded": RefundStatus.PROCESSED,
    "reversed": RefundStatus.FAILED,
}


def _chapa_refund_status(value: object) -> str:
    """``"Refund Initiated"`` (the POST's answer) or ``"initiated"`` (verify's): ``initiated``."""
    return str(value or "").strip().lower().removeprefix("refund ")


class ChapaProvider:
    def __init__(
        self,
        *,
        base_url: str,
        secret_key: str,
        return_url: str,
        callback_url: str,
        verify_backoff_seconds: float = VERIFY_BACKOFF_SECONDS,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._secret_key = secret_key
        self._return_url = return_url
        self._callback_url = callback_url
        self._backoff = verify_backoff_seconds

    @property
    def name(self) -> PaymentProviderName:
        return PaymentProviderName.CHAPA

    @property
    def refunds_in_background(self) -> bool:
        return True

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self._base_url,
            timeout=PROVIDER_TIMEOUT_SECONDS,
            headers={"Authorization": f"Bearer {self._secret_key}"},
        )

    async def initialize(self, payment: Payment, customer: User) -> InitResult:
        parcel = payment.parcel_id is not None
        target = "parcel_id" if parcel else "checkout_group_id"
        body: dict[str, Any] = {
            "amount": santim_to_etb(payment.amount_santim),
            "currency": CURRENCY_ETB,
            "tx_ref": payment.tx_ref,
            **_customer_fields(customer),
            "callback_url": self._callback_url,
            "return_url": self._return_url,
            "customization": {
                "title": CHAPA_TITLE,
                "description": CHAPA_PARCEL_DESCRIPTION if parcel else CHAPA_DESCRIPTION,
            },
            "meta": {target: str(payment.parcel_id if parcel else payment.checkout_group_id)},
        }
        try:
            async with self._client() as client:
                response = await client.post("/transaction/initialize", json=body)
        except httpx.HTTPError as exc:
            logger.warning(
                "chapa.initialize_failed", tx_ref=payment.tx_ref, error=type(exc).__name__
            )
            raise PaymentProviderError() from exc
        data = _json(response)
        checkout_url = (data.get("data") or {}).get("checkout_url")
        if response.status_code != 200 or data.get("status") != "success" or not checkout_url:
            logger.warning(
                "chapa.initialize_refused",
                tx_ref=payment.tx_ref,
                http_status=response.status_code,
                message=str(data.get("message"))[:200],
            )
            raise PaymentProviderError()
        return InitResult(checkout_url=str(checkout_url), raw=data)

    async def _get(self, path: str, **log: str) -> httpx.Response:
        """GET with retries on network errors and 5xx. Raises ``PaymentProviderError``."""
        async with self._client() as client:
            for attempt in range(1, VERIFY_ATTEMPTS + 1):
                try:
                    response = await client.get(path)
                except httpx.HTTPError as exc:
                    if attempt == VERIFY_ATTEMPTS:
                        logger.warning("chapa.get_failed", error=type(exc).__name__, **log)
                        raise PaymentProviderError() from exc
                else:
                    if response.status_code < 500 or attempt == VERIFY_ATTEMPTS:
                        return response
                await asyncio.sleep(self._backoff * 2 ** (attempt - 1))
        raise AssertionError("unreachable")  # pragma: no cover

    async def verify(self, tx_ref: str) -> VerifyResult:
        response = await self._get(f"/transaction/verify/{quote(tx_ref, safe='')}", tx_ref=tx_ref)
        body = _json(response)
        data = body.get("data")
        if response.status_code in (400, 404) and not data:
            if str(body.get("message", "")).strip().lower() == _CHAPA_NOT_PAID_YET:
                return VerifyResult(status=VerifiedStatus.PENDING, raw=body)
            # "Invalid transaction or Transaction not found": checkout never opened.
            return VerifyResult(status=VerifiedStatus.NOT_FOUND, raw=body)
        if response.status_code != 200 or not isinstance(data, dict):
            logger.warning("chapa.verify_refused", tx_ref=tx_ref, http_status=response.status_code)
            raise PaymentProviderError()
        status = _CHAPA_STATUSES.get(str(data.get("status", "")).lower(), VerifiedStatus.PENDING)
        if data.get("tx_ref") not in (None, tx_ref):
            # Never accept another transaction's result for this one.
            logger.error("chapa.verify_tx_ref_mismatch", tx_ref=tx_ref)
            raise PaymentProviderError()
        if data.get("mode") == "test" and not is_chapa_test_key(self._secret_key):
            # Test money never pays a live order.
            logger.error("chapa.verify_mode_mismatch", tx_ref=tx_ref)
            raise PaymentProviderError()
        reference = data.get("reference")
        currency = data.get("currency")
        return VerifyResult(
            status=status,
            amount_santim=etb_to_santim(data.get("amount")),
            currency=str(currency) if currency is not None else None,
            provider_reference=str(reference) if reference else None,
            raw=body,
        )

    async def refund(
        self, payment: Payment, amount_santim: int, *, reference: str, reason: str
    ) -> RefundResult:
        # The path takes Chapa's reference of the payment, not our tx_ref (docs/payments.md).
        paid_as = payment.provider_reference or payment.tx_ref
        form = {
            "amount": santim_to_etb(amount_santim),
            "reason": reason[:CHAPA_REASON_MAX_LENGTH],
            "reference": reference,
        }
        try:
            async with self._client() as client:
                response = await client.post(f"/refund/{quote(paid_as, safe='')}", data=form)
        except httpx.HTTPError as exc:
            logger.warning("chapa.refund_failed", reference=reference, error=type(exc).__name__)
            raise PaymentProviderError() from exc
        body = _json(response)
        data = body.get("data")
        if response.status_code >= 500 or not body:
            logger.warning(
                "chapa.refund_unclear", reference=reference, http_status=response.status_code
            )
            raise PaymentProviderError()
        if response.status_code >= 400 or body.get("status") != "success":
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
        # The docs' text calls the reference ref_id, their sample response ref.
        return self._refund_result(body, data if isinstance(data, dict) else {})

    async def verify_refund(self, provider_reference: str) -> RefundResult:
        response = await self._get(
            f"/refund/{quote(provider_reference, safe='')}/verify", ref_id=provider_reference
        )
        body = _json(response)
        data = body.get("data")
        if response.status_code != 200 or not isinstance(data, dict):
            logger.warning(
                "chapa.verify_refund_refused",
                ref_id=provider_reference,
                http_status=response.status_code,
            )
            raise PaymentProviderError()
        return self._refund_result(body, data)

    @staticmethod
    def _refund_result(body: dict[str, Any], data: dict[str, Any]) -> RefundResult:
        provider_status = _chapa_refund_status(data.get("status"))
        # An unknown status is still in progress: verify asks again.
        status = _CHAPA_REFUND_STATUSES.get(provider_status, RefundStatus.REQUESTED)
        ref_id = data.get("ref_id") or data.get("ref")
        return RefundResult(
            status=status,
            provider_reference=str(ref_id) if ref_id else None,
            provider_status=provider_status or None,
            failure_reason=(
                "Chapa reversed the refund: the money is back in our Chapa balance."
                if status == RefundStatus.FAILED
                else None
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

    async def initialize(self, payment: Payment, customer: User) -> InitResult:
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


def build_provider(settings: Settings, redis: Redis) -> PaymentProvider:
    if settings.payment_provider == "chapa":
        if (
            settings.chapa_secret_key is None
            or settings.payment_return_url is None
            or settings.payment_callback_url is None
        ):  # Settings refuse to load like this; kept for the type checker.
            raise RuntimeError("Chapa settings are incomplete")
        return ChapaProvider(
            base_url=settings.chapa_base_url,
            secret_key=settings.chapa_secret_key.get_secret_value(),
            return_url=settings.payment_return_url,
            callback_url=settings.payment_callback_url,
        )
    return FakeProvider(redis, settings.public_api_base_url)
