"""Payouts through Chapa's API v2 (docs.chapa.global), from our Chapa balance.

Chapa's amounts are whole cents of a birr: our santim. ``send`` is made once,
with an ``Idempotency-Key``. What a refusal means was seen in test mode: a bad
account is ``INVALID_FORMAT``; everything else, such as "API transfers are
disabled for this business", is not the payee's fault.
"""

from typing import Any, Final
from urllib.parse import quote

import httpx
import structlog

from app.modules.payments.errors import PaymentProviderError
from app.modules.payments.models import CURRENCY_ETB
from app.modules.payments.providers import ChapaClient, chapa_status, json_body, whole_santim
from app.modules.payouts.models import PayoutMethod, PayoutProviderName
from app.modules.payouts.providers import PayoutBank, Transfer, TransferResult, TransferStatus

logger = structlog.get_logger(__name__)

COUNTRY: Final = "ET"
TELEBIRR_SLUG: Final = "telebirr"
REASON: Final = "AdamaGo payout"
# Definite answers: Chapa read the request and did not make the payout.
REFUSED_STATUSES: Final = frozenset({400, 404, 422})

# "Create Payout" page, "Payout Status Lifecycle", in lower case. The states
# that wait for someone (blocked, auth_needed, otp_needed) are not final.
_STATUSES: Final = {
    "success": TransferStatus.PAID,
    "failed": TransferStatus.FAILED,
    "reversed": TransferStatus.FAILED,
}
_NEEDS_ATTENTION: Final = frozenset({"blocked", "auth_needed", "otp_needed", "otp_failed"})


def _error_code(body: dict[str, Any]) -> str | None:
    error = body.get("error")
    return error.get("code") if isinstance(error, dict) else None


def _message(body: dict[str, Any]) -> str:
    return str(body.get("message"))[:200]


def _bank(row: object) -> PayoutBank | None:
    """A destination in Ethiopia that takes ETB and is switched on; else None."""
    if not isinstance(row, dict) or not row.get("is_active"):
        return None
    slug, name = row.get("bank_slug"), row.get("bank_name")
    birr = (row.get("supported_currencies") or {}).get(CURRENCY_ETB)
    if not slug or not name or not isinstance(birr, dict):
        return None
    here = (birr.get("countries") or {}).get(COUNTRY) or {}
    if here.get("is_enabled") is False:
        return None
    # Wallets other than Telebirr: our payout account form has no place for them.
    if slug != TELEBIRR_SLUG and row.get("type") != "bank":
        return None
    # Per-country limits come before the currency's own.
    return PayoutBank(
        slug=str(slug),
        name=str(name),
        min_santim=whole_santim(here.get("min_amount", birr.get("default_min"))) or 0,
        max_santim=whole_santim(here.get("max_amount", birr.get("default_max"))),
        telebirr=slug == TELEBIRR_SLUG,
    )


class ChapaPayoutProvider:
    def __init__(self, client: ChapaClient) -> None:
        self._chapa = client

    @property
    def name(self) -> PayoutProviderName:
        return PayoutProviderName.CHAPA

    @property
    def automatic(self) -> bool:
        return True

    async def _data(self, path: str, params: dict[str, str]) -> Any:
        response = await self._chapa.get(path, params=params, request=path)
        body = json_body(response)
        if response.status_code != 200 or body.get("status") != "success":
            logger.warning(
                "chapa.request_refused",
                path=path,
                http_status=response.status_code,
                message=_message(body),
            )
            raise PaymentProviderError()
        return body.get("data")

    async def banks(self) -> list[PayoutBank]:
        rows = await self._data("/payouts/banks", {"country": COUNTRY})
        banks = [bank for row in rows or [] if (bank := _bank(row)) is not None]
        if not banks:
            raise PaymentProviderError()
        return banks

    async def available_santim(self) -> int:
        data = await self._data("/balances", {"currency": CURRENCY_ETB})
        balances = data.get("available_balance") if isinstance(data, dict) else None
        amount = whole_santim((balances or {}).get(CURRENCY_ETB))
        if amount is None:
            raise PaymentProviderError()
        return amount

    async def send(self, transfer: Transfer, bank: PayoutBank) -> TransferResult:
        body = {
            "amount": transfer.amount_santim,
            "currency": CURRENCY_ETB,
            "merchant_reference": transfer.reference,
            "reason": REASON,
            "account": {
                "account_name": transfer.holder_name,
                # Chapa writes wallet numbers as 2519xxxxxxxx.
                "account_number": (
                    transfer.account.removeprefix("+")
                    if transfer.method is PayoutMethod.TELEBIRR
                    else transfer.account
                ),
                "bank_slug": bank.slug,
                "bank_name": bank.name,
            },
        }
        reference = transfer.reference
        try:
            async with self._chapa.http() as client:
                response = await client.post(
                    "/payouts", json=body, headers={"Idempotency-Key": reference}
                )
        except httpx.HTTPError as exc:
            logger.warning("chapa.payout_no_answer", reference=reference, error=type(exc).__name__)
            raise PaymentProviderError() from exc
        answer = json_body(response)
        if response.is_success and answer.get("status") == "success":
            # Only created: ``verify`` tells how it ended.
            return TransferResult(TransferStatus.QUEUED)
        code, message = _error_code(answer), _message(answer)
        logger.warning(
            "chapa.payout_refused",
            reference=reference,
            http_status=response.status_code,
            code=code,
            message=message,
        )
        if response.status_code not in REFUSED_STATUSES or answer.get("status") != "error":
            raise PaymentProviderError()  # unclear
        return TransferResult(
            TransferStatus.FAILED if code == "INVALID_FORMAT" else TransferStatus.REFUSED,
            failure_reason=f"Chapa refused the payout: {message}",
        )

    async def verify(self, reference: str) -> TransferResult:
        response = await self._chapa.get(
            f"/payouts/{quote(reference, safe='')}/verify", reference=reference
        )
        body = json_body(response)
        # Chapa's docs say 404; its API answers 400.
        if response.status_code in (400, 404) and _error_code(body) == "NOT_FOUND":
            return TransferResult(TransferStatus.NOT_FOUND)
        data = body.get("data")
        if response.status_code != 200 or not isinstance(data, dict):
            logger.warning(
                "chapa.payout_verify_refused",
                reference=reference,
                http_status=response.status_code,
            )
            raise PaymentProviderError()
        if data.get("merchant_reference") not in (None, reference):
            # Never accept another payout's result for this one.
            logger.error("chapa.payout_reference_mismatch", reference=reference)
            raise PaymentProviderError()
        word = chapa_status(data)
        status = _STATUSES.get(word, TransferStatus.QUEUED)
        chapa_reference = data.get("chapa_reference")
        return TransferResult(
            status,
            provider_reference=str(chapa_reference) if chapa_reference else None,
            failure_reason=(
                f"Chapa reports the payout as {word}." if status == TransferStatus.FAILED else None
            ),
            provider_status=word or None,
            needs_attention=word in _NEEDS_ATTENTION,
            amount_santim=(
                whole_santim(data.get("amount")) if data.get("currency") == CURRENCY_ETB else None
            ),
            fee_santim=whole_santim(data.get("service_fee")),
        )
