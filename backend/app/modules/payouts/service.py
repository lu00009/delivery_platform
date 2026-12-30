"""Payouts: sending merchants and couriers what the ledger says they are owed.

::

    requested ──start──> processing ──> paid | failed
        └──────────> paid | failed | cancelled

A payout is asked for by an admin (``create_payout``), by the payee
(``withdrawals.withdraw``) or by the weekly job (``withdrawals.run_weekly``);
all three go through ``request``. With the ``manual`` provider finance then
sends the money outside the app and marks the payout paid with its reference,
or failed. An automatic provider (``transfers.py``) ends in ``confirm_paid``
or ``fail``, or gives the payout back with ``hand_over``.

A party's money is counted once: requesting a payout takes its amount out of
the ledger balance at once (``payout_reserve``), and ``paid``, ``failed`` or
``cancelled`` settles that reservation. Everything that moves payout money
holds the party's lock (``parties.lock``), so payouts together never exceed
the balance. An admin may pay out up to the whole balance (409
``PAYOUT_EXCEEDS_BALANCE``); payees only what is no longer pending.

A refund can still reverse earnings that were already paid out. The ledger
then shows a debt, which later earnings repay; nothing is paid meanwhile.
Every status change is in ``payout_status_history``; admin actions are
audited too.
"""

import uuid
from datetime import datetime

import sentry_sdk
import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import Page, PageParams
from app.modules.audit.dependencies import AdminActor
from app.modules.audit.service import record_admin_action
from app.modules.couriers import repository as couriers_repository
from app.modules.couriers.errors import CourierNotFound
from app.modules.idempotency import service as idempotency
from app.modules.ledger import service as ledger
from app.modules.payouts import accounts, notify, parties, repository
from app.modules.payouts.errors import (
    InvalidPayoutStatus,
    PayoutExceedsBalance,
    PayoutNotFound,
)
from app.modules.payouts.models import (
    OPEN_PAYOUT_STATUSES,
    CourierBonus,
    Payout,
    PayoutAccount,
    PayoutKind,
    PayoutMethod,
    PayoutPartyType,
    PayoutProviderName,
    PayoutStatus,
    PayoutStatusHistory,
)
from app.modules.payouts.repository import PartyInfo
from app.modules.payouts.schemas import (
    AdminCourierBonusOut,
    CourierBonusIn,
    CourierBonusOut,
    CourierPayoutOut,
    MerchantPayoutOut,
    PartyBalanceOut,
    PayoutAccountOut,
    PayoutCreateIn,
    PayoutFailIn,
    PayoutHistoryOut,
    PayoutMarkPaidIn,
    PayoutOut,
)
from app.modules.users.models import User

logger = structlog.get_logger(__name__)

IDEMPOTENCY_SCOPE = "payouts.create"
MARK_PAID_IDEMPOTENCY_SCOPE = "payouts.mark_paid"
AUDIT_ENTITY_TYPE = "payout"
BONUS_IDEMPOTENCY_SCOPE = "payouts.courier_bonus"
BONUS_AUDIT_ENTITY_TYPE = "courier_bonus"

party_account = parties.account_of


def payout_out(payout: Payout) -> PayoutOut:
    return PayoutOut(
        id=payout.id,
        party_type=payout.party_type,
        party_id=payout.party_id,
        kind=payout.kind,
        batch_id=payout.batch_id,
        provider=payout.provider,
        provider_status=payout.provider_status,
        amount_santim=payout.amount_santim,
        fee_santim=payout.fee_santim,
        send_santim=payout.amount_santim - payout.fee_santim,
        to_method=payout.to_method,
        to_holder_name=payout.to_holder_name,
        to_bank_name=payout.to_bank_name,
        to_account=payout.to_account,
        period_start=payout.period_start,
        period_end=payout.period_end,
        status=payout.status,
        method=payout.method,
        reference=payout.reference,
        note=payout.note,
        created_by_admin_id=payout.created_by_admin_id,
        paid_by_admin_id=payout.paid_by_admin_id,
        processing_at=payout.processing_at,
        paid_at=payout.paid_at,
        failed_at=payout.failed_at,
        failure_reason=payout.failure_reason,
        cancelled_at=payout.cancelled_at,
        created_at=payout.created_at,
        updated_at=payout.updated_at,
    )


def _snapshot(payout: Payout) -> dict[str, object]:
    return {
        "status": payout.status.value,
        "amount_santim": payout.amount_santim,
        "method": payout.method.value if payout.method else None,
        "reference": payout.reference,
        "failure_reason": payout.failure_reason,
    }


# ---------------------------------------------------------------------------
# Requesting


async def available_santim(
    session: AsyncSession, party_type: PayoutPartyType, party_id: uuid.UUID
) -> tuple[int, int]:
    """(what the party is owed, the part of it in payouts requested or being sent)."""
    balance = await ledger.balance(session, party_account(party_type, party_id))
    open_payouts = await repository.open_totals(session, party_type, party_id)
    return balance + open_payouts.reserved, open_payouts.total


async def request(
    session: AsyncSession,
    payout: Payout,
    account: PayoutAccount | None,
    *,
    actor_user_id: uuid.UUID | None,
) -> Payout:
    """Save the payout as ``requested`` and reserve its amount.

    The caller holds the party's lock and has checked the amount. ``account``
    is copied, so a later change does not redirect the payout.
    """
    payout.status = PayoutStatus.REQUESTED
    if account is not None:
        payout.to_method = account.method
        payout.to_holder_name = account.account_holder_name
        payout.to_bank_name = account.bank_name
        payout.to_account = accounts.number_of(account)
    payout = await repository.add(session, payout)
    await _add_history(session, payout, None, actor_user_id, payout.note)
    await _reserve(session, payout)
    return payout


async def _reserve(session: AsyncSession, payout: Payout) -> None:
    await ledger.reserve_payout(
        session,
        payout.id,
        party_account(payout.party_type, payout.party_id),
        payout.amount_santim,
    )


async def _add_history(
    session: AsyncSession,
    payout: Payout,
    from_status: PayoutStatus | None,
    actor_user_id: uuid.UUID | None,
    note: str | None,
) -> uuid.UUID:
    row = await repository.add_history(
        session,
        PayoutStatusHistory(
            payout_id=payout.id,
            from_status=from_status,
            to_status=payout.status,
            actor_user_id=actor_user_id,
            note=note,
        ),
    )
    return row.id


async def create_payout(
    session: AsyncSession,
    actor: AdminActor,
    now: datetime,
    idempotency_key: str,
    data: PayoutCreateIn,
) -> PayoutOut:
    claim = await idempotency.begin(
        session,
        user_id=actor.user.id,
        scope=IDEMPOTENCY_SCOPE,
        key=idempotency_key,
        payload=data.model_dump(mode="json"),
        now=now,
    )
    if claim.replay is not None:
        return PayoutOut.model_validate(claim.replay)

    await parties.lock(session, data.party_type, data.party_id)
    owed, requested = await available_santim(session, data.party_type, data.party_id)
    if data.amount_santim > owed - requested:
        raise PayoutExceedsBalance(
            details={
                "amount_santim": data.amount_santim,
                "balance_santim": owed,
                "requested_santim": requested,
                "available_santim": max(owed - requested, 0),
            }
        )
    payout = await request(
        session,
        Payout(
            party_type=data.party_type,
            party_id=data.party_id,
            kind=PayoutKind.ADMIN,
            amount_santim=data.amount_santim,
            period_start=data.period_start,
            period_end=data.period_end,
            note=data.note,
            created_by_admin_id=actor.user.id,
        ),
        await repository.get_account(session, data.party_type, data.party_id),
        actor_user_id=actor.user.id,
    )
    await record_admin_action(
        session,
        actor,
        action="payout.create",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=payout.id,
        before=None,
        after={
            **_snapshot(payout),
            "party_type": payout.party_type.value,
            "party_id": str(payout.party_id),
        },
    )
    out = payout_out(payout)
    await idempotency.finish(session, claim, status=201, body=out.model_dump(mode="json"))
    return out


# ---------------------------------------------------------------------------
# Status changes


async def _lock_payout(
    session: AsyncSession, payout_id: uuid.UUID, allowed: tuple[PayoutStatus, ...]
) -> tuple[Payout, PartyInfo]:
    """The payout locked, after its party; 409 unless its status is ``allowed``.

    A payout requested by a release that did not reserve in the ledger is
    reserved here, so every open payout settles the same way.
    """
    unlocked = await repository.get(session, payout_id)
    if unlocked is None:
        raise PayoutNotFound(details={"payout_id": str(payout_id)})
    party = await parties.lock(session, unlocked.party_type, unlocked.party_id)
    payout = await repository.lock(session, payout_id)
    if payout is None:  # payouts are never deleted
        raise PayoutNotFound(details={"payout_id": str(payout_id)})
    if payout.status not in allowed:
        raise InvalidPayoutStatus(details={"status": payout.status.value})
    await _reserve(session, payout)
    return payout, party


async def _check_still_owed(session: AsyncSession, payout: Payout) -> None:
    """409 if a refund took the balance below zero since the payout was requested."""
    balance = await ledger.balance(session, party_account(payout.party_type, payout.party_id))
    if balance < 0:
        raise PayoutExceedsBalance(
            details={
                "amount_santim": payout.amount_santim,
                "balance_santim": balance + payout.amount_santim,
            }
        )


async def start(
    session: AsyncSession, payout_id: uuid.UUID, now: datetime, *, actor_user_id: uuid.UUID | None
) -> Payout:
    """requested -> processing: someone, or a provider, is about to send the money."""
    payout, _ = await _lock_payout(session, payout_id, (PayoutStatus.REQUESTED,))
    await _check_still_owed(session, payout)
    payout.status = PayoutStatus.PROCESSING
    payout.processing_at = now
    await repository.save(session)
    await _add_history(session, payout, PayoutStatus.REQUESTED, actor_user_id, None)
    return payout


async def lock_for_provider(session: AsyncSession, payout_id: uuid.UUID) -> Payout:
    """The payout locked, whatever its status, to apply a provider's answer."""
    payout, _ = await _lock_payout(session, payout_id, tuple(PayoutStatus))
    return payout


async def hand_over(
    session: AsyncSession, payout_id: uuid.UUID, reason: str, now: datetime
) -> Payout:
    """The provider cannot send it, and has not: finance does, by hand. Stays reserved."""
    payout, _ = await _lock_payout(session, payout_id, OPEN_PAYOUT_STATUSES)
    before = payout.status
    payout.status = PayoutStatus.REQUESTED
    payout.processing_at = None
    payout.provider = PayoutProviderName.MANUAL.value
    payout.provider_status = None
    payout.note = reason
    await repository.save(session)
    await _add_history(session, payout, before, None, reason)
    return payout


async def _pay(
    session: AsyncSession,
    payout: Payout,
    party: PartyInfo,
    now: datetime,
    *,
    method: PayoutMethod,
    reference: str,
    actor_user_id: uuid.UUID | None,
) -> None:
    before = payout.status
    payout.status = PayoutStatus.PAID
    payout.method = method
    payout.reference = reference
    payout.paid_by_admin_id = actor_user_id
    payout.paid_at = now
    await repository.save(session)
    await ledger.record_payout(
        session,
        payout.id,
        party_account(payout.party_type, payout.party_id),
        payout.amount_santim,
        payout.fee_santim,
    )
    event_id = await _add_history(session, payout, before, actor_user_id, reference)
    notify.paid(session, payout, event_id, party.user_id)


async def confirm_paid(
    session: AsyncSession, payout_id: uuid.UUID, reference: str, now: datetime
) -> Payout:
    """A provider confirmed the transfer. Confirming a paid payout again changes nothing.

    The money is gone, so a balance that dropped meanwhile does not refuse it.
    """
    payout, party = await _lock_payout(
        session, payout_id, (PayoutStatus.PROCESSING, PayoutStatus.PAID)
    )
    if payout.status == PayoutStatus.PAID:
        return payout
    if payout.to_method is None:
        raise RuntimeError("a payout sent by a provider has a destination")
    await _pay(
        session,
        payout,
        party,
        now,
        method=payout.to_method,
        reference=reference,
        actor_user_id=None,
    )
    return payout


async def fail(
    session: AsyncSession,
    payout_id: uuid.UUID,
    reason: str,
    now: datetime,
    *,
    actor_user_id: uuid.UUID | None = None,
) -> Payout:
    """The money was not sent: back to the party's balance, who is told. Admins are alerted."""
    payout, party = await _lock_payout(session, payout_id, OPEN_PAYOUT_STATUSES)
    before = payout.status
    payout.status = PayoutStatus.FAILED
    payout.failed_at = now
    payout.failure_reason = reason
    await repository.save(session)
    await _release(session, payout)
    event_id = await _add_history(session, payout, before, actor_user_id, reason)
    notify.failed(session, payout, event_id, party.user_id)
    logger.error("payout.failed", payout_id=str(payout.id), provider=payout.provider)
    sentry_sdk.capture_message(f"Payout {payout.id} failed ({payout.provider})", level="error")
    return payout


async def _release(session: AsyncSession, payout: Payout) -> None:
    await ledger.release_payout(
        session,
        payout.id,
        party_account(payout.party_type, payout.party_id),
        payout.amount_santim,
    )


async def _audit(
    session: AsyncSession, actor: AdminActor, action: str, payout: Payout, before: PayoutStatus
) -> None:
    await record_admin_action(
        session,
        actor,
        action=f"payout.{action}",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=payout.id,
        before={"status": before.value, "amount_santim": payout.amount_santim},
        after=_snapshot(payout),
    )


async def _status_of(session: AsyncSession, payout_id: uuid.UUID) -> PayoutStatus:
    payout = await repository.get(session, payout_id)
    if payout is None:
        raise PayoutNotFound(details={"payout_id": str(payout_id)})
    return payout.status


async def start_by_admin(
    session: AsyncSession, actor: AdminActor, payout_id: uuid.UUID, now: datetime
) -> PayoutOut:
    payout = await start(session, payout_id, now, actor_user_id=actor.user.id)
    # Finance sends it: no provider must.
    payout.provider = PayoutProviderName.MANUAL.value
    payout.provider_status = None
    await _audit(session, actor, "start", payout, PayoutStatus.REQUESTED)
    return payout_out(payout)


async def mark_paid(
    session: AsyncSession,
    actor: AdminActor,
    payout_id: uuid.UUID,
    data: PayoutMarkPaidIn,
    now: datetime,
    idempotency_key: str,
) -> PayoutOut:
    """Record the transfer finance made and write the payout's ledger entries."""
    claim = await idempotency.begin(
        session,
        user_id=actor.user.id,
        scope=MARK_PAID_IDEMPOTENCY_SCOPE,
        key=idempotency_key,
        payload={"payout_id": str(payout_id), **data.model_dump(mode="json")},
        now=now,
    )
    if claim.replay is not None:
        return PayoutOut.model_validate(claim.replay)
    payout, party = await _lock_payout(session, payout_id, OPEN_PAYOUT_STATUSES)
    await _check_still_owed(session, payout)
    before = payout.status
    if before == PayoutStatus.REQUESTED:  # no provider was asked to send it
        payout.provider = PayoutProviderName.MANUAL.value
        payout.provider_status = None
    await _pay(
        session,
        payout,
        party,
        now,
        method=data.method,
        reference=data.reference,
        actor_user_id=actor.user.id,
    )
    await _audit(session, actor, "mark_paid", payout, before)
    out = payout_out(payout)
    await idempotency.finish(session, claim, status=200, body=out.model_dump(mode="json"))
    return out


async def fail_by_admin(
    session: AsyncSession,
    actor: AdminActor,
    payout_id: uuid.UUID,
    data: PayoutFailIn,
    now: datetime,
) -> PayoutOut:
    before = await _status_of(session, payout_id)
    payout = await fail(session, payout_id, data.reason, now, actor_user_id=actor.user.id)
    await _audit(session, actor, "fail", payout, before)
    return payout_out(payout)


async def cancel_payout(
    session: AsyncSession, actor: AdminActor, payout_id: uuid.UUID, now: datetime
) -> PayoutOut:
    """Release a ``requested`` payout's amount: nobody started to send it."""
    payout, _ = await _lock_payout(session, payout_id, (PayoutStatus.REQUESTED,))
    payout.status = PayoutStatus.CANCELLED
    payout.cancelled_at = now
    await repository.save(session)
    await _release(session, payout)
    await _add_history(session, payout, PayoutStatus.REQUESTED, actor.user.id, None)
    await _audit(session, actor, "cancel", payout, PayoutStatus.REQUESTED)
    return payout_out(payout)


# ---------------------------------------------------------------------------
# Reading


def _account_or_none(
    found: dict[repository.Party, PayoutAccount],
    party_type: PayoutPartyType,
    party_id: uuid.UUID,
    name: str | None,
    now: datetime,
) -> PayoutAccountOut | None:
    account = found.get((party_type, party_id))
    return accounts.account_out(account, name or "", now) if account else None


async def _with_party(
    session: AsyncSession, payouts: list[Payout], now: datetime
) -> list[PayoutOut]:
    keys = [(p.party_type, p.party_id) for p in payouts]
    names = await repository.party_names(session, keys)
    found = await repository.accounts_for(session, keys)
    out = []
    for p in payouts:
        name = names.get((p.party_type, p.party_id))
        account = _account_or_none(found, p.party_type, p.party_id, name, now)
        out.append(payout_out(p).model_copy(update={"party_name": name, "payout_account": account}))
    return out


async def get_payout(session: AsyncSession, payout_id: uuid.UUID, now: datetime) -> PayoutOut:
    payout = await repository.get(session, payout_id)
    if payout is None:
        raise PayoutNotFound(details={"payout_id": str(payout_id)})
    [out] = await _with_party(session, [payout], now)
    history = [
        PayoutHistoryOut(
            from_status=row.from_status,
            to_status=row.to_status,
            by=parties.user_label(user),
            note=row.note,
            at=row.created_at,
        )
        for row, user in await repository.history(session, payout_id)
    ]
    return out.model_copy(update={"history": history})


async def list_payouts(
    session: AsyncSession,
    *,
    status: PayoutStatus | None,
    kind: PayoutKind | None,
    batch_id: uuid.UUID | None,
    party_type: PayoutPartyType | None,
    party_id: uuid.UUID | None,
    page: PageParams,
    now: datetime,
) -> Page[PayoutOut]:
    rows = await repository.list_payouts(
        session,
        status=status,
        kind=kind,
        batch_id=batch_id,
        party_type=party_type,
        party_id=party_id,
        limit=page.fetch_limit,
        offset=page.offset,
    )
    return page.build(await _with_party(session, rows, now))


async def party_balances(
    session: AsyncSession,
    party_type: PayoutPartyType,
    page: PageParams,
    *,
    q: str | None,
    nonzero_only: bool,
    settled_before: datetime,
    now: datetime,
) -> Page[PartyBalanceOut]:
    rows = await repository.party_balances(
        session,
        party_type,
        q=q,
        nonzero_only=nonzero_only,
        limit=page.fetch_limit,
        offset=page.offset,
    )
    found = await repository.accounts_for(session, ((party_type, row[0]) for row in rows))
    held = await ledger.held(
        session, [party_account(party_type, row[0]) for row in rows], settled_before
    )
    return page.build(
        [
            PartyBalanceOut(
                party_type=party_type,
                party_id=party_id,
                name=name,
                balance_santim=owed,
                requested_santim=requested,
                available_santim=owed - requested,
                pending_santim=min(
                    held.get(party_account(party_type, party_id), 0), max(owed - requested, 0)
                ),
                payout_account=_account_or_none(found, party_type, party_id, name, now),
            )
            for party_id, name, owed, requested in rows
        ]
    )


def courier_payout_out(payout: Payout) -> CourierPayoutOut:
    """A payout as the payee sees it."""
    return CourierPayoutOut(
        id=payout.id,
        amount_santim=payout.amount_santim,
        period_start=payout.period_start,
        period_end=payout.period_end,
        status=payout.status,
        method=payout.method,
        reference=payout.reference,
        paid_at=payout.paid_at,
        kind=payout.kind,
        fee_santim=payout.fee_santim,
        sent_to=(
            accounts.describe(payout.to_method, payout.to_bank_name, payout.to_account)
            if payout.to_method is not None and payout.to_account is not None
            else None
        ),
        failed_at=payout.failed_at,
        cancelled_at=payout.cancelled_at,
        created_at=payout.created_at,
    )


def merchant_payout_out(payout: Payout) -> MerchantPayoutOut:
    return MerchantPayoutOut.model_validate(courier_payout_out(payout).model_dump())


async def _payouts_of(session: AsyncSession, party: PartyInfo, page: PageParams) -> list[Payout]:
    return await repository.list_payouts(
        session,
        status=None,
        party_type=party.party_type,
        party_id=party.id,
        limit=page.fetch_limit,
        offset=page.offset,
    )


async def list_courier_payouts(
    session: AsyncSession, user: User, page: PageParams
) -> Page[CourierPayoutOut]:
    """The calling courier's payouts, newest first."""
    party = await parties.of_courier(session, user)
    return page.build([courier_payout_out(p) for p in await _payouts_of(session, party, page)])


async def list_merchant_payouts(
    session: AsyncSession, user: User, merchant_id: uuid.UUID | None, page: PageParams
) -> Page[MerchantPayoutOut]:
    """The payouts of the merchant ``user`` owns (``merchant_id``, or their only one)."""
    party = await parties.of_owner(session, user, merchant_id)
    return page.build([merchant_payout_out(p) for p in await _payouts_of(session, party, page)])


# ---------------------------------------------------------------------------
# Courier bonuses


def _admin_name(admin: User) -> str | None:
    return admin.full_name or admin.email


def admin_bonus_out(bonus: CourierBonus, admin: User) -> AdminCourierBonusOut:
    return AdminCourierBonusOut(
        id=bonus.id,
        courier_id=bonus.courier_id,
        amount_santim=bonus.amount_santim,
        reason=bonus.reason,
        granted_by_admin_id=bonus.granted_by_admin_id,
        granted_by_name=_admin_name(admin),
        created_at=bonus.created_at,
    )


async def grant_courier_bonus(
    session: AsyncSession,
    actor: AdminActor,
    now: datetime,
    idempotency_key: str,
    courier_id: uuid.UUID,
    data: CourierBonusIn,
) -> AdminCourierBonusOut:
    """Give a courier a bonus: credited to them in full, paid with their next payout. Audited."""
    claim = await idempotency.begin(
        session,
        user_id=actor.user.id,
        scope=BONUS_IDEMPOTENCY_SCOPE,
        key=idempotency_key,
        payload={"courier_id": str(courier_id), **data.model_dump(mode="json")},
        now=now,
    )
    if claim.replay is not None:
        return AdminCourierBonusOut.model_validate(claim.replay)

    if await couriers_repository.get(session, courier_id) is None:
        raise CourierNotFound(details={"courier_id": str(courier_id)})
    # Same lock as payouts, so a payout's balance check never races a bonus.
    await ledger.lock_account(session, ledger.courier_account(courier_id))
    bonus = await repository.add_bonus(
        session,
        CourierBonus(
            courier_id=courier_id,
            amount_santim=data.amount_santim,
            reason=data.reason,
            granted_by_admin_id=actor.user.id,
        ),
    )
    await ledger.record_courier_bonus(session, bonus.id, courier_id, bonus.amount_santim)
    await record_admin_action(
        session,
        actor,
        action="courier_bonus.grant",
        entity_type=BONUS_AUDIT_ENTITY_TYPE,
        entity_id=bonus.id,
        before=None,
        after={
            "courier_id": str(courier_id),
            "amount_santim": bonus.amount_santim,
            "reason": bonus.reason,
        },
    )
    out = admin_bonus_out(bonus, actor.user)
    await idempotency.finish(session, claim, status=201, body=out.model_dump(mode="json"))
    return out


async def list_courier_bonuses(
    session: AsyncSession, courier_id: uuid.UUID, page: PageParams
) -> Page[AdminCourierBonusOut]:
    """One courier's bonuses, newest first (admin)."""
    if await couriers_repository.get(session, courier_id) is None:
        raise CourierNotFound(details={"courier_id": str(courier_id)})
    rows = await repository.list_bonuses(
        session, courier_id, limit=page.fetch_limit, offset=page.offset
    )
    return page.build([admin_bonus_out(bonus, admin) for bonus, admin in rows])


async def list_my_bonuses(
    session: AsyncSession, user: User, page: PageParams
) -> Page[CourierBonusOut]:
    """The calling courier's bonuses, newest first."""
    courier = await couriers_repository.get_by_user(session, user.id)
    if courier is None:
        raise CourierNotFound()
    rows = await repository.list_bonuses(
        session, courier.id, limit=page.fetch_limit, offset=page.offset
    )
    return page.build(
        [
            CourierBonusOut(
                id=b.id, amount_santim=b.amount_santim, reason=b.reason, created_at=b.created_at
            )
            for b, _ in rows
        ]
    )
