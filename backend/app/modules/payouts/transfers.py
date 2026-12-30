"""Sending payouts through an automatic provider, and finding out how they ended.

``run`` (every 5 minutes, and after a withdrawal or the weekly payout) sends
what is requested and asks about what is under way; ``check`` asks about one
payout, after a webhook. A webhook's own word is never used.

Money is sent once at most: a payout is committed as ``processing``, with its
reference, before the provider is called, and never called for again. After
that only the provider's verify, or finance, ends it:

- paid, for exactly our amount: ``paid``;
- failed or reversed: ``failed``, the money is back in the payee's balance;
- anything that needs a person: ``provider_status`` says what, finance is
  alerted once, and the payout stays ``processing``.

A payout the provider cannot take (its bank or amount, or it refuses for a
reason that is not the account) goes back to ``requested`` for finance to
send by hand. One that our balance at the provider does not cover waits.
"""

import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Final

import sentry_sdk
import structlog
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import ExternalServiceError
from app.modules.payouts import banks, repository, service
from app.modules.payouts.errors import InvalidPayoutStatus, PayoutExceedsBalance
from app.modules.payouts.models import Payout, PayoutStatus
from app.modules.payouts.providers import (
    PayoutBank,
    PayoutProvider,
    Transfer,
    TransferResult,
    TransferStatus,
    transfer_reference,
)

logger = structlog.get_logger(__name__)

Sessions = async_sessionmaker[AsyncSession]

BATCH: Final = 200
# A payout the provider does not know this long after it was sent never arrived.
UNKNOWN_AFTER: Final = timedelta(minutes=10)

# ``provider_status`` values of our own; the others are the provider's words.
LOW_BALANCE: Final = "low_balance"
EXCEEDS_BALANCE: Final = "exceeds_balance"
NOT_FOUND: Final = "not_found"
AMOUNT_MISMATCH: Final = "amount_mismatch"


def _alert(event: str, message: str, **log: object) -> None:
    logger.error(event, **log)
    sentry_sdk.capture_message(message, level="error")


async def run(sessionmaker: Sessions, redis: Redis, provider: PayoutProvider, now: datetime) -> int:
    """Send what is due, then ask about everything under way. Returns how many were sent."""
    if not provider.automatic:
        return 0
    async with sessionmaker() as guard:
        # One run at a time: two would count the same balance twice.
        if not await repository.try_transfers_lock(guard):
            return 0
        sent = await _send_due(sessionmaker, redis, provider, now)
        async with sessionmaker() as session:
            under_way = await repository.under_way(session, provider.name, BATCH)
        await _each(under_way, lambda payout_id: _check(sessionmaker, provider, payout_id, now))
        await guard.commit()  # gives the lock back
    return sent


async def _each(ids: list[uuid.UUID], work: Callable[[uuid.UUID], Awaitable[None]]) -> None:
    """One payout's trouble does not stop the others."""
    for payout_id in ids:
        try:
            await work(payout_id)
        except ExternalServiceError:
            logger.warning("payout.check_postponed", payout_id=str(payout_id))
        except Exception:
            logger.exception("payout.check_error", payout_id=str(payout_id))


# ---------------------------------------------------------------------------
# Sending


async def _send_due(
    sessionmaker: Sessions, redis: Redis, provider: PayoutProvider, now: datetime
) -> int:
    async with sessionmaker() as session:
        due = await repository.due(session, provider.name, BATCH)
    if not due:
        return 0
    try:
        listed = await banks.load(redis, provider, now)
        left = await provider.available_santim()
    except ExternalServiceError:
        logger.warning("payouts.sending_postponed", waiting=len(due))
        return 0
    sent = 0
    for payout in due:
        try:
            amount = payout.amount_santim - payout.fee_santim
            bank, problem = _destination(payout, listed, amount)
            if bank is None:
                await _hand_over(sessionmaker, payout.id, problem, now)
            elif amount > left:
                await _wait(sessionmaker, payout.id, LOW_BALANCE, available_santim=left)
            elif await _send(sessionmaker, provider, payout.id, bank, now):
                left -= amount
                sent += 1
        except Exception:
            logger.exception("payout.send_error", payout_id=str(payout.id))
    return sent


def _destination(
    payout: Payout, listed: list[PayoutBank], amount: int
) -> tuple[PayoutBank | None, str]:
    """The bank to send to, or None and why the provider cannot take the payout."""
    if payout.to_method is None:
        return None, "The payout has no account to send to."
    bank = banks.find(listed, payout.to_method, payout.to_bank_name)
    if bank is None:
        return None, "Chapa does not send to this bank."
    if amount < bank.min_santim or (bank.max_santim is not None and amount > bank.max_santim):
        return None, "The amount is outside Chapa's limits for this bank."
    return bank, ""


async def _hand_over(
    sessionmaker: Sessions, payout_id: uuid.UUID, reason: str, now: datetime
) -> None:
    async with sessionmaker() as session:
        try:
            await service.hand_over(session, payout_id, reason, now)
        except InvalidPayoutStatus:  # finance was faster
            return
        await session.commit()
    _alert(
        "payout.handed_over",
        f"Payout {payout_id} must be sent by hand: {reason}",
        payout_id=str(payout_id),
        reason=reason,
    )


async def _wait(sessionmaker: Sessions, payout_id: uuid.UUID, why: str, **log: object) -> None:
    async with sessionmaker() as session:
        payout = await repository.lock(session, payout_id)
        if payout is None or payout.status != PayoutStatus.REQUESTED:
            return
        await _note(session, payout, why, needs_attention=True, **log)
        await session.commit()


async def _send(
    sessionmaker: Sessions,
    provider: PayoutProvider,
    payout_id: uuid.UUID,
    bank: PayoutBank,
    now: datetime,
) -> bool:
    """True unless it is certain that no money left."""
    try:
        async with sessionmaker() as session:
            payout = await service.start(session, payout_id, now, actor_user_id=None)
            payout.transfer_reference = transfer_reference(payout_id)
            payout.provider_status = None
            transfer = _transfer(payout, payout.transfer_reference)
            await session.commit()
    except InvalidPayoutStatus:  # cancelled, or taken over by finance, meanwhile
        return False
    except PayoutExceedsBalance:  # a refund took the money back
        await _wait(sessionmaker, payout_id, EXCEEDS_BALANCE)
        return False
    try:
        result = await provider.send(transfer, bank)
    except ExternalServiceError:
        # It may have arrived: only verify can tell.
        logger.warning("payout.send_unclear", payout_id=str(payout_id))
        return True
    if result.status == TransferStatus.REFUSED:
        await _hand_over(sessionmaker, payout_id, result.failure_reason or "Refused.", now)
        return False
    if result.status == TransferStatus.FAILED:
        async with sessionmaker() as session:
            await service.fail(session, payout_id, result.failure_reason or "Refused.", now)
            await session.commit()
        return False
    logger.info("payout.sent", payout_id=str(payout_id), reference=transfer.reference)
    return True


def _transfer(payout: Payout, reference: str) -> Transfer:
    if payout.to_method is None or payout.to_holder_name is None or payout.to_account is None:
        raise RuntimeError("a payout sent by a provider has a destination")
    return Transfer(
        reference=reference,
        amount_santim=payout.amount_santim - payout.fee_santim,
        method=payout.to_method,
        holder_name=payout.to_holder_name,
        bank_name=payout.to_bank_name,
        account=payout.to_account,
    )


# ---------------------------------------------------------------------------
# Finding out


async def check(
    sessionmaker: Sessions, provider: PayoutProvider, reference: str, now: datetime
) -> None:
    """Ask about the payout with this reference, whatever its status here."""
    async with sessionmaker() as session:
        payout = await repository.by_transfer_reference(session, reference)
    if payout is None or not provider.automatic:
        logger.warning("payout.unknown_reference", reference=reference)
        return
    await _check(sessionmaker, provider, payout.id, now)


async def _check(
    sessionmaker: Sessions, provider: PayoutProvider, payout_id: uuid.UUID, now: datetime
) -> None:
    async with sessionmaker() as session:
        payout = await repository.get(session, payout_id)
    if payout is None or payout.transfer_reference is None:
        return
    result = await provider.verify(payout.transfer_reference)
    async with sessionmaker() as session:
        await _apply(session, payout, result, now)
        await session.commit()


def _exact(payout: Payout, result: TransferResult) -> bool:
    """Our amount, or that plus the provider's fee."""
    amount = payout.amount_santim - payout.fee_santim
    return result.amount_santim in (amount, amount + (result.fee_santim or 0))


async def _apply(
    session: AsyncSession, seen: Payout, result: TransferResult, now: datetime
) -> None:
    payout = await service.lock_for_provider(session, seen.id)
    if payout.status != PayoutStatus.PROCESSING:
        _check_settled(payout, result)
        return
    if result.status == TransferStatus.PAID:
        if not _exact(payout, result):
            await _note(
                session,
                payout,
                AMOUNT_MISMATCH,
                needs_attention=True,
                reported_santim=result.amount_santim,
            )
            return
        payout.provider_status = result.provider_status
        reference = result.provider_reference or payout.transfer_reference or ""
        await service.confirm_paid(session, payout.id, reference, now)
    elif result.status == TransferStatus.FAILED:
        payout.provider_status = result.provider_status
        await service.fail(session, payout.id, result.failure_reason or "Failed.", now)
    elif result.status == TransferStatus.NOT_FOUND:
        if payout.processing_at is None or now - payout.processing_at >= UNKNOWN_AFTER:
            await _note(session, payout, NOT_FOUND, needs_attention=True)
    else:
        await _note(session, payout, result.provider_status, needs_attention=result.needs_attention)


def _check_settled(payout: Payout, result: TransferResult) -> None:
    """The payout ended here already. Alert when the provider says the opposite."""
    paid_here = payout.status == PayoutStatus.PAID
    opposite = TransferStatus.FAILED if paid_here else TransferStatus.PAID
    if result.status == opposite:
        _alert(
            "payout.provider_disagrees",
            f"Payout {payout.id} is {payout.status.value} here "
            f"but {result.provider_status} at the provider",
            payout_id=str(payout.id),
            status=payout.status.value,
            provider_status=result.provider_status,
        )


async def _note(
    session: AsyncSession,
    payout: Payout,
    provider_status: str | None,
    *,
    needs_attention: bool,
    **log: object,
) -> None:
    """Keep the provider's word; alert finance when it is new and needs a person."""
    if payout.provider_status == provider_status:
        return
    payout.provider_status = provider_status
    await repository.save(session)
    if needs_attention:
        _alert(
            "payout.needs_attention",
            f"Payout {payout.id} needs attention: {provider_status}",
            payout_id=str(payout.id),
            provider_status=provider_status,
            **log,
        )
