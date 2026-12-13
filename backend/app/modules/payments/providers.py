"""Payment provider adapters, selected by ``PAYMENT_PROVIDER``.

    initialize(payment, customer) -> InitResult   # the hosted checkout URL
    verify(tx_ref) -> VerifyResult                # the provider's word on the payment
    refund(payment, amount_santim) -> RefundResult

- ``ChapaProvider``: Chapa's hosted checkout (``/transaction/initialize``,
  ``/transaction/verify/{tx_ref}``). Amounts are sent in ETB with two
  decimals, converted from santim exactly. Refunds are not integrated: they
  come back ``manual_required``.
- ``FakeProvider`` (dev and tests): the checkout URL is a local page with
  Success / Fail buttons; the outcome is kept in Redis so the API and the
  worker see the same answer. Settings refuse it unless ``ENV=dev``.

Every HTTP call times out after ``PROVIDER_TIMEOUT_SECONDS``. Only ``verify``
(a GET) is retried with backoff; ``initialize`` and ``refund`` are not
idempotent and never retried. Secrets and customer details are never logged.
"""

import asyncio
import hashlib
import hmac
import json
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
    status: RefundStatus  # processed, failed or manual_required
    provider_reference: str | None = None
    failure_reason: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


class PaymentProvider(Protocol):
    @property
    def name(self) -> PaymentProviderName: ...

    async def initialize(self, payment: Payment, customer: User) -> InitResult:
        """Register the payment with the provider and return its checkout URL. Never retried."""
        ...

    async def verify(self, tx_ref: str) -> VerifyResult:
        """Ask the provider for the payment's state. Raise ``PaymentProviderError`` on failure."""
        ...

    async def refund(self, payment: Payment, amount_santim: int) -> RefundResult:
        """Refund ``amount_santim`` of the payment, or say it must be done by hand."""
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
CHAPA_TITLE = "Adama Delivery"  # Chapa limits the title to 16 characters
CHAPA_DESCRIPTION = "Order payment"


def chapa_signature_valid(secret: str, body: bytes, headers: Mapping[str, str]) -> bool:
    """True when a Chapa signature header is the HMAC-SHA256 (hex) of ``body`` with ``secret``.

    Compared in constant time. ``headers`` keys must be lower case.
    """
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest().encode()
    for name in CHAPA_SIGNATURE_HEADERS:
        given = headers.get(name)
        if given and hmac.compare_digest(given.strip().lower().encode(), expected):
            return True
    return False


def _local_phone(phone: str | None) -> str | None:
    """``+251911223344`` -> ``0911223344``, the format Chapa's form expects."""
    if phone and phone.startswith("+251") and len(phone) == 13:
        return "0" + phone[4:]
    return None


def _names(full_name: str | None) -> tuple[str, str]:
    parts = (full_name or "").split()
    if not parts:
        return "Customer", "Customer"
    return parts[0], " ".join(parts[1:]) or parts[0]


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
}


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

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self._base_url,
            timeout=PROVIDER_TIMEOUT_SECONDS,
            headers={"Authorization": f"Bearer {self._secret_key}"},
        )

    async def initialize(self, payment: Payment, customer: User) -> InitResult:
        first_name, last_name = _names(customer.full_name)
        body: dict[str, Any] = {
            "amount": santim_to_etb(payment.amount_santim),
            "currency": CURRENCY_ETB,
            "tx_ref": payment.tx_ref,
            "first_name": first_name,
            "last_name": last_name,
            "callback_url": self._callback_url,
            "return_url": self._return_url,
            "customization": {"title": CHAPA_TITLE, "description": CHAPA_DESCRIPTION},
        }
        if customer.email:
            body["email"] = customer.email
        if phone := _local_phone(customer.phone):
            body["phone_number"] = phone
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

    async def _get_verify(self, tx_ref: str) -> httpx.Response:
        path = f"/transaction/verify/{quote(tx_ref, safe='')}"
        async with self._client() as client:
            for attempt in range(1, VERIFY_ATTEMPTS + 1):
                try:
                    response = await client.get(path)
                except httpx.HTTPError as exc:
                    if attempt == VERIFY_ATTEMPTS:
                        logger.warning(
                            "chapa.verify_failed", tx_ref=tx_ref, error=type(exc).__name__
                        )
                        raise PaymentProviderError() from exc
                else:
                    if response.status_code < 500 or attempt == VERIFY_ATTEMPTS:
                        return response
                await asyncio.sleep(self._backoff * 2 ** (attempt - 1))
        raise AssertionError("unreachable")  # pragma: no cover

    async def verify(self, tx_ref: str) -> VerifyResult:
        response = await self._get_verify(tx_ref)
        body = _json(response)
        data = body.get("data")
        if response.status_code in (400, 404) and not data:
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
        reference = data.get("reference")
        currency = data.get("currency")
        return VerifyResult(
            status=status,
            amount_santim=etb_to_santim(data.get("amount")),
            currency=str(currency) if currency is not None else None,
            provider_reference=str(reference) if reference else None,
            raw=body,
        )

    async def refund(self, payment: Payment, amount_santim: int) -> RefundResult:
        return RefundResult(
            status=RefundStatus.MANUAL_REQUIRED,
            failure_reason="Chapa refunds are not integrated: refund from the Chapa dashboard.",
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

    async def refund(self, payment: Payment, amount_santim: int) -> RefundResult:
        return RefundResult(
            status=RefundStatus.PROCESSED,
            provider_reference=f"FAKE-REFUND-{uuid7().hex}",
            raw={"status": "success", "amount_santim": amount_santim},
        )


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
