"""Payout provider adapters, selected by ``PAYOUT_PROVIDER``: how a payout's money is sent.

- ``ManualProvider`` (the default): finance sends the money outside the app
  and marks the payout paid, or failed, in the admin queue.

A provider that sends money itself sets ``automatic`` and implements ``send``
and ``verify``. The contract its caller relies on:

- ``send`` is never retried: a transfer is not idempotent. The caller first
  commits the payout as ``processing`` (``service.start``), then sends. After
  a timeout or an unclear answer (``ExternalServiceError``) the payout stays
  ``processing`` and only ``verify`` decides.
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
from app.modules.payouts.models import PayoutMethod, PayoutProviderName


def transfer_reference(payout_id: uuid.UUID) -> str:
    """Our reference of a payout's transfer: ``PO-<32 hex digits>``."""
    return f"PO-{payout_id.hex}"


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


@dataclass(frozen=True)
class TransferResult:
    status: TransferStatus
    # The provider's own reference, recorded on the payout when it is paid.
    provider_reference: str | None = None
    failure_reason: str | None = None


class PayoutProvider(Protocol):
    @property
    def name(self) -> PayoutProviderName: ...

    @property
    def automatic(self) -> bool:
        """True when the provider sends the money; False when finance does."""
        ...

    async def send(self, transfer: Transfer) -> TransferResult:
        """Ask the provider to send the money, once. Raise ``ExternalServiceError`` if unclear."""
        ...

    async def verify(self, reference: str) -> TransferResult:
        """The provider's word on a transfer, by our reference. Safe to repeat."""
        ...


class ManualProvider:
    """Finance sends the money. ``send`` and ``verify`` have nothing to do."""

    @property
    def name(self) -> PayoutProviderName:
        return PayoutProviderName.MANUAL

    @property
    def automatic(self) -> bool:
        return False

    async def send(self, transfer: Transfer) -> TransferResult:
        return TransferResult(TransferStatus.QUEUED)

    async def verify(self, reference: str) -> TransferResult:
        return TransferResult(TransferStatus.QUEUED)


def build_payout_provider(settings: Settings) -> PayoutProvider:
    # ``payout_provider`` has one value today; a new provider is chosen here.
    return ManualProvider()
