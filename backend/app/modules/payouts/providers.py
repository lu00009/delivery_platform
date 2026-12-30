"""Payout provider adapters, selected by ``PAYOUT_PROVIDER``: how a payout's money is sent.

- ``ManualProvider`` (the default): finance sends the money outside the app
  and marks the payout paid, or failed, in the admin queue.
- ``ChapaPayoutProvider`` (``chapa.py``): Chapa sends it from our balance there.

A provider that sends money itself sets ``automatic``. The contract its
caller (``transfers.py``) relies on:

- ``send`` is never retried. The caller first commits the payout as
  ``processing`` (``service.start``), then sends. After a timeout or an
  unclear answer (``ExternalServiceError``) the payout stays ``processing``
  and only ``verify`` decides.
- ``Transfer.reference`` is ours, unique per payout, and what ``verify`` and
  webhooks are matched by.
- The result is applied with ``service.confirm_paid`` or ``service.fail``;
  ``fail`` returns the money to the party's balance and alerts admins, and is
  allowed from ``processing`` however late the failure arrives.
- Account numbers and phones are never logged.
"""

import uuid
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from app.core.config import Settings
from app.core.references import short_reference
from app.modules.payouts.models import PayoutMethod, PayoutProviderName


def transfer_reference(payout_id: uuid.UUID) -> str:
    """Our reference of a payout's transfer: ``PO-`` and 17 letters or digits."""
    return short_reference("PO", payout_id)


@dataclass(frozen=True)
class PayoutBank:
    """A bank (or Telebirr) the provider can send to."""

    slug: str
    name: str
    min_santim: int
    max_santim: int | None
    telebirr: bool = False


@dataclass(frozen=True)
class Transfer:
    """What to send: the payout less its fee, to the account it was requested for."""

    reference: str
    amount_santim: int
    method: PayoutMethod
    holder_name: str
    # None for Telebirr.
    bank_name: str | None
    # The bank account number, or the Telebirr phone (+2519xxxxxxxx).
    account: str


class TransferStatus(StrEnum):
    QUEUED = "queued"  # accepted; the final result comes later
    PAID = "paid"
    FAILED = "failed"
    NOT_FOUND = "not_found"  # verify only: the provider does not know the reference
    # send only: certainly not sent, for a reason that is not the payee's account
    REFUSED = "refused"


@dataclass(frozen=True)
class TransferResult:
    status: TransferStatus
    # The provider's own reference, recorded on the payout when it is paid.
    provider_reference: str | None = None
    failure_reason: str | None = None
    # The provider's own word for the status, for finance.
    provider_status: str | None = None
    # It waits for someone: blocked, or a code or approval is needed.
    needs_attention: bool = False
    # verify only: what was sent, and the provider's fee.
    amount_santim: int | None = None
    fee_santim: int | None = None


class PayoutProvider(Protocol):
    @property
    def name(self) -> PayoutProviderName: ...

    @property
    def automatic(self) -> bool:
        """True when the provider sends the money; False when finance does."""
        ...

    async def banks(self) -> list[PayoutBank]:
        """Where it can send birr. Raise ``ExternalServiceError`` on failure."""
        ...

    async def available_santim(self) -> int:
        """What it can send now. Raise ``ExternalServiceError`` on failure."""
        ...

    async def send(self, transfer: Transfer, bank: PayoutBank) -> TransferResult:
        """Ask the provider to send the money, once. Raise ``ExternalServiceError`` if unclear."""
        ...

    async def verify(self, reference: str) -> TransferResult:
        """The provider's word on a transfer, by our reference. Safe to repeat."""
        ...


class ManualProvider:
    """Finance sends the money, to any bank. The rest has nothing to do."""

    @property
    def name(self) -> PayoutProviderName:
        return PayoutProviderName.MANUAL

    @property
    def automatic(self) -> bool:
        return False

    async def banks(self) -> list[PayoutBank]:
        return []

    async def available_santim(self) -> int:
        return 0

    async def send(self, transfer: Transfer, bank: PayoutBank) -> TransferResult:
        return TransferResult(TransferStatus.QUEUED)

    async def verify(self, reference: str) -> TransferResult:
        return TransferResult(TransferStatus.QUEUED)


def build_payout_provider(settings: Settings) -> PayoutProvider:
    if settings.payout_provider == "chapa":
        # Imported here: chapa.py builds on this module.
        from app.modules.payments.providers import ChapaClient
        from app.modules.payouts.chapa import ChapaPayoutProvider

        # Settings refuse to load like this; kept for the type checker.
        if settings.chapa_secret_key is None:
            raise RuntimeError("Chapa settings are incomplete")
        return ChapaPayoutProvider(
            ChapaClient(
                base_url=settings.chapa_base_url,
                secret_key=settings.chapa_secret_key.get_secret_value(),
            )
        )
    return ManualProvider()
