"""Payouts: an admin sends a merchant or courier what the ledger says they are owed.

The transfer itself is manual (bank or Telebirr, outside the platform). An
admin creates a payout (``requested``) and, once the money is sent, marks it
``paid`` with the transfer's reference: only then are the ledger entries
written (party -amount, ``payment_gateway`` +amount).

A party's balance never goes negative: creating a payout is refused (409
``PAYOUT_EXCEEDS_BALANCE``) when its amount is more than the balance minus
the payouts already ``requested``, and marking one paid checks the balance
again. Both run under a transaction-scoped lock on the party's ledger
account, so two admins cannot pay out the same money at once.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import Page, PageParams
from app.core.phone import normalize_phone
from app.modules.audit.dependencies import AdminActor
from app.modules.audit.service import record_admin_action
from app.modules.couriers import repository as couriers_repository
from app.modules.couriers.errors import CourierNotFound
from app.modules.idempotency import service as idempotency
from app.modules.ledger import service as ledger
from app.modules.merchants import repository as merchants_repository
from app.modules.merchants import service as merchants_service
from app.modules.merchants.errors import MerchantNotFound
from app.modules.payouts import repository
from app.modules.payouts.errors import (
    InvalidPayoutStatus,
    PayoutAccountNotFound,
    PayoutExceedsBalance,
    PayoutNotFound,
)
from app.modules.payouts.models import (
    CourierBonus,
    Payout,
    PayoutAccount,
    PayoutMethod,
    PayoutPartyType,
    PayoutStatus,
)
from app.modules.payouts.schemas import (
    AdminCourierBonusOut,
    CourierBonusIn,
    CourierBonusOut,
    CourierPayoutOut,
    MerchantPayoutOut,
    PartyBalanceOut,
    PayoutAccountIn,
    PayoutAccountOut,
    PayoutCreateIn,
    PayoutMarkPaidIn,
    PayoutOut,
)
from app.modules.users.models import User

IDEMPOTENCY_SCOPE = "payouts.create"
MARK_PAID_IDEMPOTENCY_SCOPE = "payouts.mark_paid"
AUDIT_ENTITY_TYPE = "payout"
BONUS_IDEMPOTENCY_SCOPE = "payouts.courier_bonus"
BONUS_AUDIT_ENTITY_TYPE = "courier_bonus"


def party_account(party_type: PayoutPartyType, party_id: uuid.UUID) -> str:
    match party_type:
        case PayoutPartyType.MERCHANT:
            return ledger.merchant_account(party_id)
        case PayoutPartyType.COURIER:
            return ledger.courier_account(party_id)


def payout_out(payout: Payout) -> PayoutOut:
    return PayoutOut(
        id=payout.id,
        party_type=payout.party_type,
        party_id=payout.party_id,
        amount_santim=payout.amount_santim,
        period_start=payout.period_start,
        period_end=payout.period_end,
        status=payout.status,
        method=payout.method,
        reference=payout.reference,
        note=payout.note,
        created_by_admin_id=payout.created_by_admin_id,
        paid_by_admin_id=payout.paid_by_admin_id,
        paid_at=payout.paid_at,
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
    }


async def _require_party(
    session: AsyncSession, party_type: PayoutPartyType, party_id: uuid.UUID
) -> None:
    match party_type:
        case PayoutPartyType.MERCHANT:
            if await merchants_repository.get(session, party_id) is None:
                raise MerchantNotFound(details={"merchant_id": str(party_id)})
        case PayoutPartyType.COURIER:
            if await couriers_repository.get(session, party_id) is None:
                raise CourierNotFound(details={"courier_id": str(party_id)})


async def available_santim(
    session: AsyncSession, party_type: PayoutPartyType, party_id: uuid.UUID
) -> tuple[int, int]:
    """(ledger balance, amount in ``requested`` payouts) of the party."""
    balance = await ledger.balance(session, party_account(party_type, party_id))
    requested = await repository.requested_total(session, party_type, party_id)
    return balance, requested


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

    await _require_party(session, data.party_type, data.party_id)
    await ledger.lock_account(session, party_account(data.party_type, data.party_id))
    balance, requested = await available_santim(session, data.party_type, data.party_id)
    if data.amount_santim > balance - requested:
        raise PayoutExceedsBalance(
            details={
                "amount_santim": data.amount_santim,
                "balance_santim": balance,
                "requested_santim": requested,
                "available_santim": max(balance - requested, 0),
            }
        )
    payout = await repository.add(
        session,
        Payout(
            party_type=data.party_type,
            party_id=data.party_id,
            amount_santim=data.amount_santim,
            period_start=data.period_start,
            period_end=data.period_end,
            status=PayoutStatus.REQUESTED,
            note=data.note,
            created_by_admin_id=actor.user.id,
        ),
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


async def _lock_requested(session: AsyncSession, payout_id: uuid.UUID) -> Payout:
    """The payout locked, after its party's account lock; 409 unless still ``requested``."""
    unlocked = await repository.get(session, payout_id)
    if unlocked is None:
        raise PayoutNotFound(details={"payout_id": str(payout_id)})
    await ledger.lock_account(session, party_account(unlocked.party_type, unlocked.party_id))
    payout = await repository.lock(session, payout_id)
    if payout is None:  # payouts are never deleted
        raise PayoutNotFound(details={"payout_id": str(payout_id)})
    if payout.status != PayoutStatus.REQUESTED:
        raise InvalidPayoutStatus(details={"status": payout.status.value})
    return payout


async def mark_paid(
    session: AsyncSession,
    actor: AdminActor,
    payout_id: uuid.UUID,
    data: PayoutMarkPaidIn,
    now: datetime,
    idempotency_key: str,
) -> PayoutOut:
    """Record the manual transfer and write the payout's ledger entries."""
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
    payout = await _lock_requested(session, payout_id)
    before = _snapshot(payout)
    account = party_account(payout.party_type, payout.party_id)
    balance = await ledger.balance(session, account)
    if payout.amount_santim > balance:
        # Only if the balance shrank since the payout was requested (a refund reversal).
        raise PayoutExceedsBalance(
            details={"amount_santim": payout.amount_santim, "balance_santim": balance}
        )
    payout.status = PayoutStatus.PAID
    payout.method = data.method
    payout.reference = data.reference
    payout.paid_by_admin_id = actor.user.id
    payout.paid_at = now
    await repository.save(session)
    await ledger.record_payout(session, payout.id, account, payout.amount_santim)
    await record_admin_action(
        session,
        actor,
        action="payout.mark_paid",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=payout.id,
        before=before,
        after=_snapshot(payout),
    )
    out = payout_out(payout)
    await idempotency.finish(session, claim, status=200, body=out.model_dump(mode="json"))
    return out


async def cancel_payout(
    session: AsyncSession, actor: AdminActor, payout_id: uuid.UUID, now: datetime
) -> PayoutOut:
    """Release a ``requested`` payout's amount; nothing is written to the ledger."""
    payout = await _lock_requested(session, payout_id)
    before = _snapshot(payout)
    payout.status = PayoutStatus.CANCELLED
    payout.cancelled_at = now
    await repository.save(session)
    await record_admin_action(
        session,
        actor,
        action="payout.cancel",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=payout.id,
        before=before,
        after=_snapshot(payout),
    )
    return payout_out(payout)


async def get_payout(session: AsyncSession, payout_id: uuid.UUID) -> PayoutOut:
    payout = await repository.get(session, payout_id)
    if payout is None:
        raise PayoutNotFound(details={"payout_id": str(payout_id)})
    account = await repository.get_account(session, payout.party_type, payout.party_id)
    return payout_out(payout).model_copy(
        update={"payout_account": payout_account_out(account) if account else None}
    )


async def list_payouts(
    session: AsyncSession,
    *,
    status: PayoutStatus | None,
    party_type: PayoutPartyType | None,
    party_id: uuid.UUID | None,
    page: PageParams,
) -> Page[PayoutOut]:
    rows = await repository.list_payouts(
        session,
        status=status,
        party_type=party_type,
        party_id=party_id,
        limit=page.fetch_limit,
        offset=page.offset,
    )
    names = await repository.party_names(session, rows)
    accounts = await repository.accounts_for(session, ((p.party_type, p.party_id) for p in rows))
    return page.build(
        [
            payout_out(p).model_copy(
                update={
                    "party_name": names.get((p.party_type, p.party_id)),
                    "payout_account": _account_or_none(accounts, p.party_type, p.party_id),
                }
            )
            for p in rows
        ]
    )


async def party_balances(
    session: AsyncSession,
    party_type: PayoutPartyType,
    page: PageParams,
    *,
    q: str | None,
    nonzero_only: bool,
) -> Page[PartyBalanceOut]:
    rows = await repository.party_balances(
        session,
        party_type,
        q=q,
        nonzero_only=nonzero_only,
        limit=page.fetch_limit,
        offset=page.offset,
    )
    accounts = await repository.accounts_for(session, ((party_type, row[0]) for row in rows))
    return page.build(
        [
            PartyBalanceOut(
                party_type=party_type,
                party_id=party_id,
                name=name,
                balance_santim=balance,
                requested_santim=requested,
                available_santim=balance - requested,
                payout_account=_account_or_none(accounts, party_type, party_id),
            )
            for party_id, name, balance, requested in rows
        ]
    )


def courier_payout_out(payout: Payout) -> CourierPayoutOut:
    return CourierPayoutOut(
        id=payout.id,
        amount_santim=payout.amount_santim,
        period_start=payout.period_start,
        period_end=payout.period_end,
        status=payout.status,
        method=payout.method,
        reference=payout.reference,
        paid_at=payout.paid_at,
        cancelled_at=payout.cancelled_at,
        created_at=payout.created_at,
    )


async def list_courier_payouts(
    session: AsyncSession, user: User, page: PageParams
) -> Page[CourierPayoutOut]:
    """The calling courier's payouts, newest first."""
    courier = await couriers_repository.get_by_user(session, user.id)
    if courier is None:
        raise CourierNotFound()
    rows = await repository.list_payouts(
        session,
        status=None,
        party_type=PayoutPartyType.COURIER,
        party_id=courier.id,
        limit=page.fetch_limit,
        offset=page.offset,
    )
    return page.build([courier_payout_out(p) for p in rows])


async def list_merchant_payouts(
    session: AsyncSession, user: User, merchant_id: uuid.UUID | None, page: PageParams
) -> Page[MerchantPayoutOut]:
    """The payouts of the merchant ``user`` works for (``merchant_id``, or their only one)."""
    merchant = await merchants_service.resolve_staff_merchant(session, user, merchant_id)
    rows = await repository.list_payouts(
        session,
        status=None,
        party_type=PayoutPartyType.MERCHANT,
        party_id=merchant.id,
        limit=page.fetch_limit,
        offset=page.offset,
    )
    return page.build(
        [MerchantPayoutOut.model_validate(courier_payout_out(p).model_dump()) for p in rows]
    )


# ---------------------------------------------------------------------------
# Payout accounts: entered by the courier or the merchant's owner, read by finance


def payout_account_out(account: PayoutAccount) -> PayoutAccountOut:
    return PayoutAccountOut(
        method=account.method,
        account_holder_name=account.account_holder_name,
        bank_name=account.bank_name,
        account_number=account.account_number,
        telebirr_phone=account.telebirr_phone,
        updated_at=account.updated_at,
    )


def _account_or_none(
    accounts: dict[repository.Party, PayoutAccount],
    party_type: PayoutPartyType,
    party_id: uuid.UUID,
) -> PayoutAccountOut | None:
    account = accounts.get((party_type, party_id))
    return payout_account_out(account) if account else None


async def has_payout_account(
    session: AsyncSession, party_type: PayoutPartyType, party_id: uuid.UUID
) -> bool:
    """For the submit checks of couriers and merchants."""
    return await repository.get_account(session, party_type, party_id) is not None


async def _get_account(
    session: AsyncSession, party_type: PayoutPartyType, party_id: uuid.UUID
) -> PayoutAccountOut:
    account = await repository.get_account(session, party_type, party_id)
    if account is None:
        raise PayoutAccountNotFound()
    return payout_account_out(account)


async def _put_account(
    session: AsyncSession, party_type: PayoutPartyType, party_id: uuid.UUID, data: PayoutAccountIn
) -> PayoutAccountOut:
    # Every column is written, so switching method clears the other one's fields.
    values: dict[str, Any] = {
        "method": data.method,
        "account_holder_name": data.account_holder_name,
        "bank_name": data.bank_name,
        "account_number": data.account_number,
        "telebirr_phone": (
            normalize_phone(data.telebirr_phone)
            if data.method is PayoutMethod.TELEBIRR and data.telebirr_phone is not None
            else None
        ),
    }
    account = await repository.put_account(session, party_type, party_id, values)
    return payout_account_out(account)


async def _my_courier_id(session: AsyncSession, user: User) -> uuid.UUID:
    courier = await couriers_repository.get_by_user(session, user.id)
    if courier is None:
        raise CourierNotFound()
    return courier.id


async def _owned_merchant_id(
    session: AsyncSession, user: User, merchant_id: uuid.UUID
) -> uuid.UUID:
    merchant = await merchants_repository.get_for_owner(session, user.id, merchant_id)
    if merchant is None:
        raise MerchantNotFound()
    return merchant.id


async def get_courier_account(session: AsyncSession, user: User) -> PayoutAccountOut:
    return await _get_account(session, PayoutPartyType.COURIER, await _my_courier_id(session, user))


async def put_courier_account(
    session: AsyncSession, user: User, data: PayoutAccountIn
) -> PayoutAccountOut:
    courier_id = await _my_courier_id(session, user)
    return await _put_account(session, PayoutPartyType.COURIER, courier_id, data)


async def get_merchant_account(
    session: AsyncSession, user: User, merchant_id: uuid.UUID
) -> PayoutAccountOut:
    owned = await _owned_merchant_id(session, user, merchant_id)
    return await _get_account(session, PayoutPartyType.MERCHANT, owned)


async def put_merchant_account(
    session: AsyncSession, user: User, merchant_id: uuid.UUID, data: PayoutAccountIn
) -> PayoutAccountOut:
    owned = await _owned_merchant_id(session, user, merchant_id)
    return await _put_account(session, PayoutPartyType.MERCHANT, owned, data)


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
