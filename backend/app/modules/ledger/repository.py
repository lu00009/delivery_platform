import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import Date, cast, exists, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.ledger.models import LedgerEntry, LedgerEntryType

LOCAL_TIMEZONE_NAME = "Africa/Addis_Ababa"


async def event_exists(session: AsyncSession, event_key: str) -> bool:
    found = await session.scalar(select(exists().where(LedgerEntry.event_key == event_key)))
    return bool(found)


async def add_all(session: AsyncSession, entries: Sequence[LedgerEntry]) -> None:
    session.add_all(entries)
    await session.flush()


async def entries_of_event(session: AsyncSession, event_key: str) -> list[LedgerEntry]:
    result = await session.scalars(
        select(LedgerEntry).where(LedgerEntry.event_key == event_key).order_by(LedgerEntry.id)
    )
    return list(result)


async def balance(session: AsyncSession, account: str) -> int:
    total = await session.scalar(
        select(func.coalesce(func.sum(LedgerEntry.amount_santim), 0)).where(
            LedgerEntry.account == account
        )
    )
    return int(total or 0)


_HELD_SQL = text("""
WITH jobs AS (
    SELECT account, order_id, parcel_id,
           sum(amount_santim) AS net,
           min(created_at) FILTER (WHERE amount_santim > 0) AS earned_at
    FROM ledger_entries
    WHERE account = ANY(:accounts) AND (order_id IS NOT NULL OR parcel_id IS NOT NULL)
    GROUP BY account, order_id, parcel_id
)
SELECT account, sum(net)
FROM jobs
WHERE net > 0 AND (
    earned_at > :settled_before
    OR EXISTS (
        SELECT 1 FROM complaints c
        WHERE c.order_id = jobs.order_id AND c.created_by_role::text = 'customer'
          AND c.status::text IN ('open', 'in_progress')
    )
    OR (
        SELECT r.status::text FROM refunds r
        WHERE r.order_id = jobs.order_id OR r.parcel_id = jobs.parcel_id
        ORDER BY r.created_at DESC, r.id DESC LIMIT 1
    ) IN ('requested', 'failed')
)
GROUP BY account
""")


async def held(
    session: AsyncSession, accounts: Sequence[str], settled_before: datetime
) -> dict[str, int]:
    """Per account, the money of orders and parcels that cannot be withdrawn yet.

    Held while the job was earned after ``settled_before``, while a customer's
    complaint about the order is open, and while its latest refund is still
    being made or has failed. What a refund already took back is not counted:
    each job counts with what is left of it.
    """
    if not accounts:
        return {}
    rows = await session.execute(
        _HELD_SQL, {"accounts": list(accounts), "settled_before": settled_before}
    )
    return {account: int(amount) for account, amount in rows}


async def has_entries(session: AsyncSession, account: str) -> bool:
    found = await session.scalar(select(exists().where(LedgerEntry.account == account)))
    return bool(found)


async def lock_account(session: AsyncSession, account: str) -> None:
    """Serialise writers that check an account's balance, until the transaction ends.

    A transaction-scoped advisory lock on the account name: two payouts for
    the same party run one after the other, so both cannot pass the balance
    check on the same money.
    """
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:account, 0))"),
        {"account": f"ledger:{account}"},
    )


@dataclass(frozen=True)
class DayTypeTotal:
    day: date
    entry_type: LedgerEntryType
    amount_santim: int
    # Distinct orders with a positive entry of this type that day.
    credited_orders: int


async def daily_totals(
    session: AsyncSession, account: str, start: datetime, end: datetime
) -> list[DayTypeTotal]:
    """Sums per local (Africa/Addis_Ababa) day and entry type, for ``start <= created_at < end``."""
    day = cast(func.timezone(LOCAL_TIMEZONE_NAME, LedgerEntry.created_at), Date).label("day")
    rows = await session.execute(
        select(
            day,
            LedgerEntry.entry_type,
            func.sum(LedgerEntry.amount_santim),
            func.count(func.distinct(LedgerEntry.order_id)).filter(LedgerEntry.amount_santim > 0),
        )
        .where(
            LedgerEntry.account == account,
            LedgerEntry.created_at >= start,
            LedgerEntry.created_at < end,
        )
        .group_by(day, LedgerEntry.entry_type)
    )
    return [
        DayTypeTotal(day=d, entry_type=t, amount_santim=int(s), credited_orders=int(n))
        for d, t, s, n in rows
    ]


@dataclass(frozen=True)
class DayParcelTotal:
    day: date
    entry_type: LedgerEntryType
    amount_santim: int
    # Distinct parcels with a positive entry of this type that day.
    credited_parcels: int


async def daily_parcel_totals(
    session: AsyncSession, account: str, start: datetime, end: datetime
) -> list[DayParcelTotal]:
    """Like ``daily_totals``, for the entries tagged with a parcel only."""
    day = cast(func.timezone(LOCAL_TIMEZONE_NAME, LedgerEntry.created_at), Date).label("day")
    rows = await session.execute(
        select(
            day,
            LedgerEntry.entry_type,
            func.sum(LedgerEntry.amount_santim),
            func.count(func.distinct(LedgerEntry.parcel_id)).filter(LedgerEntry.amount_santim > 0),
        )
        .where(
            LedgerEntry.account == account,
            LedgerEntry.parcel_id.is_not(None),
            LedgerEntry.created_at >= start,
            LedgerEntry.created_at < end,
        )
        .group_by(day, LedgerEntry.entry_type)
    )
    return [
        DayParcelTotal(day=d, entry_type=t, amount_santim=int(s), credited_parcels=int(n))
        for d, t, s, n in rows
    ]


async def parcel_credits(
    session: AsyncSession,
    account: str,
    entry_types: Sequence[LedgerEntryType],
    *,
    limit: int,
    offset: int,
) -> list[LedgerEntry]:
    """``account``'s positive entries of ``entry_types`` tagged with a parcel, newest first."""
    result = await session.scalars(
        select(LedgerEntry)
        .where(
            LedgerEntry.account == account,
            LedgerEntry.parcel_id.is_not(None),
            LedgerEntry.entry_type.in_(entry_types),
            LedgerEntry.amount_santim > 0,
        )
        .order_by(LedgerEntry.created_at.desc(), LedgerEntry.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result)


async def parcel_balance(session: AsyncSession, account: str, parcel_id: uuid.UUID) -> int:
    """What ``account`` holds for one parcel (the sum of its entries tagged with the parcel)."""
    total = await session.scalar(
        select(func.coalesce(func.sum(LedgerEntry.amount_santim), 0)).where(
            LedgerEntry.account == account, LedgerEntry.parcel_id == parcel_id
        )
    )
    return int(total or 0)


async def order_balance(session: AsyncSession, account: str, order_id: uuid.UUID) -> int:
    """What ``account`` holds for one order (the sum of its entries tagged with the order)."""
    total = await session.scalar(
        select(func.coalesce(func.sum(LedgerEntry.amount_santim), 0)).where(
            LedgerEntry.account == account, LedgerEntry.order_id == order_id
        )
    )
    return int(total or 0)


async def nonzero_balances(
    session: AsyncSession, account_prefix: str, *, limit: int, offset: int
) -> list[tuple[str, int]]:
    """Accounts starting with ``account_prefix`` whose balance is not zero, largest first."""
    total = func.sum(LedgerEntry.amount_santim)
    result = await session.execute(
        select(LedgerEntry.account, total)
        .where(LedgerEntry.account.startswith(account_prefix, autoescape=True))
        .group_by(LedgerEntry.account)
        .having(total != 0)
        .order_by(func.abs(total).desc(), LedgerEntry.account)
        .limit(limit)
        .offset(offset)
    )
    return [(row[0], int(row[1])) for row in result.all()]
