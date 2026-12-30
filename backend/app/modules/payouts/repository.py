import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import String, and_, cast, exists, func, literal, or_, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.couriers.models import Courier, CourierStatus
from app.modules.ledger.models import LedgerEntry
from app.modules.merchants.models import Merchant, MerchantStatus
from app.modules.payouts.models import (
    OPEN_PAYOUT_STATUSES,
    CourierBonus,
    Payout,
    PayoutAccount,
    PayoutAccountChange,
    PayoutBatch,
    PayoutKind,
    PayoutPartyType,
    PayoutProviderName,
    PayoutStatus,
    PayoutStatusHistory,
    PlatformFundsReport,
)
from app.modules.users.models import User

# Reserved in the ledger; only payouts requested by an older release are not (yet).
_RESERVED = exists().where(
    LedgerEntry.event_key == literal("payout_reserve:") + cast(Payout.id, String)
)


@dataclass(frozen=True)
class PartyInfo:
    """The merchant or courier a payout is for."""

    party_type: PayoutPartyType
    id: uuid.UUID
    # The courier's name, or the business name the merchant registered.
    name: str
    # Who is notified: the courier, or the merchant's owner.
    user_id: uuid.UUID
    approved: bool
    # Approved now or before: suspended parties were approved once.
    reviewed: bool
    auto_weekly_payout: bool


def _merchant_info(m: Merchant) -> PartyInfo:
    return PartyInfo(
        party_type=PayoutPartyType.MERCHANT,
        id=m.id,
        name=m.name,
        user_id=m.owner_user_id,
        approved=m.status == MerchantStatus.APPROVED,
        reviewed=m.status in (MerchantStatus.APPROVED, MerchantStatus.SUSPENDED),
        auto_weekly_payout=m.auto_weekly_payout,
    )


def _courier_info(c: Courier) -> PartyInfo:
    return PartyInfo(
        party_type=PayoutPartyType.COURIER,
        id=c.id,
        name=c.full_name,
        user_id=c.user_id,
        approved=c.status == CourierStatus.APPROVED,
        reviewed=c.status in (CourierStatus.APPROVED, CourierStatus.SUSPENDED),
        auto_weekly_payout=c.auto_weekly_payout,
    )


async def get_party(
    session: AsyncSession, party_type: PayoutPartyType, party_id: uuid.UUID, *, lock: bool = False
) -> PartyInfo | None:
    """The party; with ``lock`` its row is locked until the transaction ends.

    ``FOR NO KEY UPDATE``: orders that reference the row can still be written.
    """
    if party_type == PayoutPartyType.MERCHANT:
        merchants = select(Merchant).where(Merchant.id == party_id)
        if lock:
            merchants = merchants.with_for_update(key_share=True).execution_options(
                populate_existing=True
            )
        merchant = await session.scalar(merchants)
        return _merchant_info(merchant) if merchant is not None else None
    couriers = select(Courier).where(Courier.id == party_id)
    if lock:
        couriers = couriers.with_for_update(key_share=True).execution_options(
            populate_existing=True
        )
    courier = await session.scalar(couriers)
    return _courier_info(courier) if courier is not None else None


async def set_auto_weekly_payout(
    session: AsyncSession, party_type: PayoutPartyType, party_id: uuid.UUID, enabled: bool
) -> None:
    """The caller holds the party's lock."""
    party: Merchant | Courier
    if party_type == PayoutPartyType.MERCHANT:
        party = await session.get_one(Merchant, party_id)
    else:
        party = await session.get_one(Courier, party_id)
    party.auto_weekly_payout = enabled
    await session.flush()


async def add(session: AsyncSession, payout: Payout) -> Payout:
    session.add(payout)
    await session.flush()
    return payout


async def save(session: AsyncSession) -> None:
    await session.flush()


async def get(session: AsyncSession, payout_id: uuid.UUID) -> Payout | None:
    payout: Payout | None = await session.get(Payout, payout_id)
    return payout


async def lock(session: AsyncSession, payout_id: uuid.UUID) -> Payout | None:
    payout: Payout | None = await session.scalar(
        select(Payout)
        .where(Payout.id == payout_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return payout


# pg_try_advisory_xact_lock key: one run of ``transfers.run`` at a time.
TRANSFERS_ADVISORY_LOCK_KEY = 0x7061_796F_7574  # "payout"


async def try_transfers_lock(session: AsyncSession) -> bool:
    """Held until the transaction ends; False if another run has it."""
    taken = await session.scalar(
        select(func.pg_try_advisory_xact_lock(TRANSFERS_ADVISORY_LOCK_KEY))
    )
    return bool(taken)


async def due(session: AsyncSession, provider: PayoutProviderName, limit: int) -> list[Payout]:
    """What the provider has yet to be asked to send, oldest first."""
    result = await session.scalars(
        select(Payout)
        .where(Payout.status == PayoutStatus.REQUESTED, Payout.provider == provider.value)
        .order_by(Payout.created_at, Payout.id)
        .limit(limit)
    )
    return list(result)


async def under_way(
    session: AsyncSession, provider: PayoutProviderName, limit: int
) -> list[uuid.UUID]:
    """What the provider was asked to send and has not settled, latest first."""
    result = await session.scalars(
        select(Payout.id)
        .where(
            Payout.status == PayoutStatus.PROCESSING,
            Payout.provider == provider.value,
            Payout.transfer_reference.is_not(None),
        )
        .order_by(Payout.processing_at.desc())
        .limit(limit)
    )
    return list(result)


async def by_transfer_reference(session: AsyncSession, reference: str) -> Payout | None:
    payout: Payout | None = await session.scalar(
        select(Payout).where(Payout.transfer_reference == reference)
    )
    return payout


@dataclass(frozen=True)
class OpenTotals:
    """A party's payouts requested or being sent."""

    total: int
    # The part already taken out of the ledger balance: all of it, but for
    # payouts requested by an older release.
    reserved: int


async def open_totals(
    session: AsyncSession, party_type: PayoutPartyType, party_id: uuid.UUID
) -> OpenTotals:
    amount = func.sum(Payout.amount_santim)
    row = (
        await session.execute(
            select(func.coalesce(amount, 0), func.coalesce(amount.filter(_RESERVED), 0)).where(
                Payout.party_type == party_type,
                Payout.party_id == party_id,
                Payout.status.in_(OPEN_PAYOUT_STATUSES),
            )
        )
    ).one()
    return OpenTotals(total=int(row[0]), reserved=int(row[1]))


async def count_on_demand_since(
    session: AsyncSession, party_type: PayoutPartyType, party_id: uuid.UUID, since: datetime
) -> int:
    """Withdrawals asked for since ``since``; failed and cancelled ones do not count."""
    return (
        await session.scalar(
            select(func.count())
            .select_from(Payout)
            .where(
                Payout.party_type == party_type,
                Payout.party_id == party_id,
                Payout.kind == PayoutKind.ON_DEMAND,
                Payout.created_at >= since,
                Payout.status.not_in((PayoutStatus.FAILED, PayoutStatus.CANCELLED)),
            )
        )
        or 0
    )


async def add_history(session: AsyncSession, row: PayoutStatusHistory) -> PayoutStatusHistory:
    session.add(row)
    await session.flush()
    return row


async def history(
    session: AsyncSession, payout_id: uuid.UUID
) -> list[tuple[PayoutStatusHistory, User | None]]:
    """The payout's statuses, oldest first, with who set each."""
    result = await session.execute(
        select(PayoutStatusHistory, User)
        .outerjoin(User, User.id == PayoutStatusHistory.actor_user_id)
        .where(PayoutStatusHistory.payout_id == payout_id)
        .order_by(PayoutStatusHistory.id)
    )
    return [(row, user) for row, user in result.all()]


async def list_payouts(
    session: AsyncSession,
    *,
    status: PayoutStatus | None,
    kind: PayoutKind | None = None,
    batch_id: uuid.UUID | None = None,
    party_type: PayoutPartyType | None,
    party_id: uuid.UUID | None,
    limit: int,
    offset: int,
) -> list[Payout]:
    statement = select(Payout)
    if status is not None:
        statement = statement.where(Payout.status == status)
    if kind is not None:
        statement = statement.where(Payout.kind == kind)
    if batch_id is not None:
        statement = statement.where(Payout.batch_id == batch_id)
    if party_type is not None:
        statement = statement.where(Payout.party_type == party_type)
    if party_id is not None:
        statement = statement.where(Payout.party_id == party_id)
    result = await session.scalars(
        statement.order_by(Payout.created_at.desc(), Payout.id.desc()).limit(limit).offset(offset)
    )
    return list(result)


async def party_names(
    session: AsyncSession, parties: Iterable[tuple[PayoutPartyType, uuid.UUID]]
) -> dict[tuple[PayoutPartyType, uuid.UUID], str]:
    keys = set(parties)
    merchant_ids = {party_id for kind, party_id in keys if kind == PayoutPartyType.MERCHANT}
    courier_ids = {party_id for kind, party_id in keys if kind == PayoutPartyType.COURIER}
    names: dict[tuple[PayoutPartyType, uuid.UUID], str] = {}
    if merchant_ids:
        for merchant_id, name in await session.execute(
            select(Merchant.id, Merchant.name).where(Merchant.id.in_(merchant_ids))
        ):
            names[(PayoutPartyType.MERCHANT, merchant_id)] = name
    if courier_ids:
        for courier_id, name in await session.execute(
            select(Courier.id, Courier.full_name).where(Courier.id.in_(courier_ids))
        ):
            names[(PayoutPartyType.COURIER, courier_id)] = name
    return names


async def party_balances(
    session: AsyncSession,
    party_type: PayoutPartyType,
    *,
    q: str | None,
    nonzero_only: bool,
    limit: int,
    offset: int,
) -> list[tuple[uuid.UUID, str, int, int]]:
    """(id, name, owed, open payouts) per merchant or courier, largest amount owed first.

    ``owed`` includes what open payouts reserved.

    The account is ``<party_type>:<id>`` (``ledger.service.merchant_account``).
    """
    party = Merchant if party_type == PayoutPartyType.MERCHANT else Courier
    name = Merchant.name if party_type == PayoutPartyType.MERCHANT else Courier.full_name
    account = literal(f"{party_type.value}:") + cast(party.id, String)
    entries = (
        select(func.coalesce(func.sum(LedgerEntry.amount_santim), 0))
        .where(LedgerEntry.account == account)
        .correlate(party)
        .scalar_subquery()
    )
    open_payouts = and_(
        Payout.party_type == party_type,
        Payout.party_id == party.id,
        Payout.status.in_(OPEN_PAYOUT_STATUSES),
    )
    requested = (
        select(func.coalesce(func.sum(Payout.amount_santim), 0))
        .where(open_payouts)
        .correlate(party)
        .scalar_subquery()
    )
    reserved = (
        select(func.coalesce(func.sum(Payout.amount_santim), 0))
        .where(open_payouts, _RESERVED)
        .correlate(party)
        .scalar_subquery()
    )
    balance = entries + reserved
    statement = select(party.id, name, balance.label("balance"), requested.label("requested"))
    if q:
        statement = statement.where(name.icontains(q.strip(), autoescape=True))
    if nonzero_only:
        statement = statement.where(or_(balance != 0, requested != 0))
    result = await session.execute(
        statement.order_by(balance.desc(), party.id).limit(limit).offset(offset)
    )
    return [(pid, pname, int(b), int(r)) for pid, pname, b, r in result]


async def add_bonus(session: AsyncSession, bonus: CourierBonus) -> CourierBonus:
    session.add(bonus)
    await session.flush()
    return bonus


async def list_bonuses(
    session: AsyncSession, courier_id: uuid.UUID, *, limit: int, offset: int
) -> list[tuple[CourierBonus, User]]:
    """The courier's bonuses with the admin who gave each, newest first."""
    result = await session.execute(
        select(CourierBonus, User)
        .join(User, User.id == CourierBonus.granted_by_admin_id)
        .where(CourierBonus.courier_id == courier_id)
        .order_by(CourierBonus.created_at.desc(), CourierBonus.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return [(bonus, admin) for bonus, admin in result.all()]


# ---------------------------------------------------------------------------
# Payout accounts

Party = tuple[PayoutPartyType, uuid.UUID]


async def get_account(
    session: AsyncSession, party_type: PayoutPartyType, party_id: uuid.UUID
) -> PayoutAccount | None:
    account: PayoutAccount | None = await session.scalar(
        select(PayoutAccount).where(
            PayoutAccount.party_type == party_type, PayoutAccount.party_id == party_id
        )
    )
    return account


async def accounts_for(
    session: AsyncSession, parties: Iterable[Party]
) -> dict[Party, PayoutAccount]:
    """The payout account of each party that has one."""
    keys = set(parties)
    if not keys:
        return {}
    result = await session.scalars(
        select(PayoutAccount).where(
            tuple_(PayoutAccount.party_type, PayoutAccount.party_id).in_(keys)
        )
    )
    return {(a.party_type, a.party_id): a for a in result}


async def put_account(
    session: AsyncSession,
    party_type: PayoutPartyType,
    party_id: uuid.UUID,
    values: dict[str, object],
) -> PayoutAccount:
    """Insert the party's account or replace its fields, in one statement.

    ``ON CONFLICT DO UPDATE``: two concurrent saves cannot both insert; the
    later one wins.
    """
    statement = (
        insert(PayoutAccount)
        .values(party_type=party_type, party_id=party_id, **values)
        .on_conflict_do_update(
            index_elements=[PayoutAccount.party_type, PayoutAccount.party_id],
            set_={**values, "updated_at": func.now()},
        )
        .returning(PayoutAccount)
        .execution_options(populate_existing=True)
    )
    account: PayoutAccount = (await session.scalars(statement)).one()
    return account


async def add_account_change(session: AsyncSession, change: PayoutAccountChange) -> None:
    session.add(change)
    await session.flush()


async def list_account_changes(
    session: AsyncSession,
    *,
    party_type: PayoutPartyType | None,
    party_id: uuid.UUID | None,
    limit: int,
    offset: int,
) -> list[tuple[PayoutAccountChange, User]]:
    """The change log with who made each change, newest first."""
    statement = select(PayoutAccountChange, User).join(
        User, User.id == PayoutAccountChange.actor_user_id
    )
    if party_type is not None:
        statement = statement.where(PayoutAccountChange.party_type == party_type)
    if party_id is not None:
        statement = statement.where(PayoutAccountChange.party_id == party_id)
    result = await session.execute(
        statement.order_by(PayoutAccountChange.created_at.desc(), PayoutAccountChange.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return [(change, user) for change, user in result.all()]


# ---------------------------------------------------------------------------
# Weekly payouts


async def get_or_create_batch(session: AsyncSession, run_date: date) -> PayoutBatch:
    await session.execute(insert(PayoutBatch).values(run_date=run_date).on_conflict_do_nothing())
    batch: PayoutBatch = (
        await session.scalars(select(PayoutBatch).where(PayoutBatch.run_date == run_date))
    ).one()
    return batch


async def finish_batch(session: AsyncSession, batch_id: uuid.UUID, at: datetime) -> None:
    batch = await session.get_one(PayoutBatch, batch_id)
    if batch.finished_at is None:
        batch.finished_at = at
        await session.flush()


async def weekly_candidates(session: AsyncSession, party_type: PayoutPartyType) -> list[uuid.UUID]:
    """Approved parties with the weekly payout on and a positive ledger balance."""
    party = Merchant if party_type == PayoutPartyType.MERCHANT else Courier
    approved = (
        Merchant.status == MerchantStatus.APPROVED
        if party_type == PayoutPartyType.MERCHANT
        else Courier.status == CourierStatus.APPROVED
    )
    balance = (
        select(func.coalesce(func.sum(LedgerEntry.amount_santim), 0))
        .where(LedgerEntry.account == literal(f"{party_type.value}:") + cast(party.id, String))
        .correlate(party)
        .scalar_subquery()
    )
    result = await session.scalars(
        select(party.id)
        .where(approved, party.auto_weekly_payout.is_(True), balance > 0)
        .order_by(party.id)
    )
    return list(result)


async def in_batch(
    session: AsyncSession, batch_id: uuid.UUID, party_type: PayoutPartyType, party_id: uuid.UUID
) -> bool:
    found = await session.scalar(
        select(
            exists().where(
                Payout.batch_id == batch_id,
                Payout.party_type == party_type,
                Payout.party_id == party_id,
            )
        )
    )
    return bool(found)


@dataclass(frozen=True)
class BatchTotals:
    batch: PayoutBatch
    payout_count: int
    total_santim: int
    open_count: int
    failed_count: int


async def list_batches(session: AsyncSession, *, limit: int, offset: int) -> list[BatchTotals]:
    """Weekly runs, newest first."""
    result = await session.execute(
        select(
            PayoutBatch,
            func.count(Payout.id),
            func.coalesce(func.sum(Payout.amount_santim), 0),
            func.count(Payout.id).filter(Payout.status.in_(OPEN_PAYOUT_STATUSES)),
            func.count(Payout.id).filter(Payout.status == PayoutStatus.FAILED),
        )
        .outerjoin(Payout, Payout.batch_id == PayoutBatch.id)
        .group_by(PayoutBatch.id)
        .order_by(PayoutBatch.run_date.desc())
        .limit(limit)
        .offset(offset)
    )
    return [BatchTotals(b, int(n), int(total), int(o), int(f)) for b, n, total, o, f in result]


# ---------------------------------------------------------------------------
# Funds check


async def open_to_send(session: AsyncSession) -> tuple[int, int]:
    """(count, amount to send) of every payout requested or being sent, fees left out."""
    row = (
        await session.execute(
            select(
                func.count(),
                func.coalesce(func.sum(Payout.amount_santim - Payout.fee_santim), 0),
            ).where(Payout.status.in_(OPEN_PAYOUT_STATUSES))
        )
    ).one()
    return int(row[0]), int(row[1])


async def paid_since(session: AsyncSession, since: datetime) -> int:
    total = await session.scalar(
        select(func.coalesce(func.sum(Payout.amount_santim - Payout.fee_santim), 0)).where(
            Payout.status == PayoutStatus.PAID, Payout.paid_at > since
        )
    )
    return int(total or 0)


async def add_funds_report(
    session: AsyncSession, report: PlatformFundsReport
) -> PlatformFundsReport:
    session.add(report)
    await session.flush()
    return report


async def latest_funds_report(session: AsyncSession) -> tuple[PlatformFundsReport, User] | None:
    row = (
        await session.execute(
            select(PlatformFundsReport, User)
            .join(User, User.id == PlatformFundsReport.reported_by_admin_id)
            .order_by(PlatformFundsReport.created_at.desc(), PlatformFundsReport.id.desc())
            .limit(1)
        )
    ).first()
    return (row[0], row[1]) if row is not None else None
