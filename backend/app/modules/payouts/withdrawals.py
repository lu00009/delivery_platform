"""Balances, on-demand withdrawals and the automatic weekly payout.

A payee's money, from the ledger:

- **pending**: earnings of orders and parcels delivered less than
  ``SETTLEMENT_HOLD_DAYS`` ago, because the payment provider has not settled
  them to the platform's bank yet, and of orders with an open customer
  complaint or an unfinished refund;
- **available**: the rest of the balance. Payouts requested or being sent have
  already left the balance. Never shown below zero.

A withdrawal (``withdraw``) and a weekly payout (``run_weekly``) both check
and reserve under the party's lock, so together they never exceed the
available balance.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.pagination import Page, PageParams
from app.modules.browse.service import LOCAL_TIMEZONE
from app.modules.idempotency import service as idempotency
from app.modules.ledger import service as ledger
from app.modules.payments import queue
from app.modules.payouts import accounts, notify, parties, repository, service
from app.modules.payouts.errors import (
    AvailableBalanceTooLow,
    PayeeNotActive,
    PayoutAccountNotFound,
    PayoutAccountUnverified,
    WithdrawalBelowMinimum,
    WithdrawalLimitReached,
    WithdrawalsPaused,
)
from app.modules.payouts.models import Payout, PayoutAccount, PayoutKind, PayoutPartyType
from app.modules.payouts.providers import PayoutProvider
from app.modules.payouts.repository import PartyInfo
from app.modules.payouts.schemas import (
    CourierPayoutOut,
    PayoutBatchOut,
    PayoutPreferencesIn,
    PayoutSummaryOut,
    WithdrawalBlock,
    WithdrawIn,
)
from app.modules.platform_settings import service as platform_settings
from app.modules.users.models import User

logger = structlog.get_logger(__name__)

IDEMPOTENCY_SCOPE = "payouts.withdraw"
# Every Monday at this local time; app.worker schedules it in UTC (no DST in Ethiopia).
WEEKLY_PAYOUT_TIME = time(9, 0)


@dataclass(frozen=True)
class PayeeMoney:
    available: int
    pending: int
    # In payouts requested or being sent.
    requested: int


def settled_before(now: datetime, hold_days: int) -> datetime:
    return now - timedelta(days=hold_days)


async def money_of(
    session: AsyncSession, party: PartyInfo, now: datetime, hold_days: int
) -> PayeeMoney:
    owed, requested = await service.available_santim(session, party.party_type, party.id)
    free = max(owed - requested, 0)
    account = parties.account_of(party.party_type, party.id)
    held = (await ledger.held(session, [account], settled_before(now, hold_days))).get(account, 0)
    pending = min(held, free)
    return PayeeMoney(available=free - pending, pending=pending, requested=requested)


def _local_day(now: datetime) -> date:
    return now.astimezone(LOCAL_TIMEZONE).date()


def _local_midnight(now: datetime) -> datetime:
    return datetime.combine(_local_day(now), time.min, tzinfo=LOCAL_TIMEZONE)


def weekly_run_date(now: datetime) -> date:
    """The latest Monday (local) up to ``now``: a job that runs late still belongs to it."""
    today = _local_day(now)
    return today - timedelta(days=today.weekday())


def next_weekly_payout(now: datetime) -> datetime:
    run = datetime.combine(weekly_run_date(now), WEEKLY_PAYOUT_TIME, tzinfo=LOCAL_TIMEZONE)
    while run <= now:
        run += timedelta(days=7)
    return run.astimezone(UTC)


# ---------------------------------------------------------------------------
# What the payee sees


async def summary(
    session: AsyncSession, party: PartyInfo, now: datetime, hold_days: int
) -> PayoutSummaryOut:
    settings = await platform_settings.withdrawal_settings(session)
    money = await money_of(session, party, now, hold_days)
    account = await repository.get_account(session, party.party_type, party.id)
    made = await repository.count_on_demand_since(
        session, party.party_type, party.id, _local_midnight(now)
    )
    left = max(settings.max_withdrawals_per_day - made, 0)
    out = accounts.account_out(account, party.name, now) if account is not None else None
    blocked: WithdrawalBlock | None = None
    if not party.approved:
        blocked = WithdrawalBlock.NOT_ACTIVE
    elif out is None:
        blocked = WithdrawalBlock.NO_ACCOUNT
    elif out.withdrawals_blocked_until is not None:
        blocked = WithdrawalBlock.ACCOUNT_CHANGED
    elif not out.verified:
        blocked = WithdrawalBlock.ACCOUNT_UNVERIFIED
    elif left == 0:
        blocked = WithdrawalBlock.DAILY_LIMIT
    elif money.available < settings.min_withdrawal_santim:
        blocked = WithdrawalBlock.BELOW_MINIMUM
    return PayoutSummaryOut(
        available_santim=money.available,
        pending_santim=money.pending,
        requested_santim=money.requested,
        settlement_hold_days=hold_days,
        min_withdrawal_santim=settings.min_withdrawal_santim,
        withdrawal_fee_santim=settings.withdrawal_fee_santim,
        max_withdrawals_per_day=settings.max_withdrawals_per_day,
        withdrawals_left_today=left,
        auto_weekly_payout=party.auto_weekly_payout,
        next_auto_payout_at=next_weekly_payout(now) if party.auto_weekly_payout else None,
        payout_account=out,
        account_change_needs_otp=await accounts.needs_otp(session, party),
        blocked=blocked,
    )


async def set_preferences(
    session: AsyncSession,
    party: PartyInfo,
    data: PayoutPreferencesIn,
    now: datetime,
    hold_days: int,
) -> PayoutSummaryOut:
    await parties.lock(session, party.party_type, party.id)
    await repository.set_auto_weekly_payout(
        session, party.party_type, party.id, data.auto_weekly_payout
    )
    updated = await parties.get(session, party.party_type, party.id)
    return await summary(session, updated, now, hold_days)


# ---------------------------------------------------------------------------
# On demand


def _usable_account(
    party: PartyInfo, account: PayoutAccount | None, now: datetime
) -> PayoutAccount:
    """The account, if money may be sent to it now."""
    if account is None:
        raise PayoutAccountNotFound()
    blocked = account.withdrawals_blocked_until
    if blocked is not None and blocked > now:
        raise WithdrawalsPaused(details={"until": blocked.isoformat()})
    if not accounts.is_verified(account, party.party_type, party.name):
        raise PayoutAccountUnverified(details={"expected_name": party.name})
    return account


async def withdraw(
    session: AsyncSession,
    provider: PayoutProvider,
    user: User,
    party: PartyInfo,
    data: WithdrawIn,
    now: datetime,
    idempotency_key: str,
    hold_days: int,
) -> CourierPayoutOut:
    """Request a payout of the payee's own money; the amount is reserved at once."""
    claim = await idempotency.begin(
        session,
        user_id=user.id,
        scope=IDEMPOTENCY_SCOPE,
        key=idempotency_key,
        payload={"party_id": str(party.id), **data.model_dump(mode="json")},
        now=now,
    )
    if claim.replay is not None:
        return CourierPayoutOut.model_validate(claim.replay)

    party = await parties.lock(session, party.party_type, party.id)
    if not party.approved:
        raise PayeeNotActive()
    account = _usable_account(
        party, await repository.get_account(session, party.party_type, party.id), now
    )
    settings = await platform_settings.withdrawal_settings(session)
    if data.amount_santim < settings.min_withdrawal_santim:
        raise WithdrawalBelowMinimum(
            details={"min_withdrawal_santim": settings.min_withdrawal_santim}
        )
    made = await repository.count_on_demand_since(
        session, party.party_type, party.id, _local_midnight(now)
    )
    if made >= settings.max_withdrawals_per_day:
        raise WithdrawalLimitReached(
            details={"max_withdrawals_per_day": settings.max_withdrawals_per_day}
        )
    money = await money_of(session, party, now, hold_days)
    if data.amount_santim > money.available:
        raise AvailableBalanceTooLow(
            details={
                "amount_santim": data.amount_santim,
                "available_santim": money.available,
                "pending_santim": money.pending,
            }
        )
    today = _local_day(now)
    payout = await service.request(
        session,
        Payout(
            party_type=party.party_type,
            party_id=party.id,
            kind=PayoutKind.ON_DEMAND,
            provider=provider.name.value,
            amount_santim=data.amount_santim,
            fee_santim=settings.withdrawal_fee_santim,
            period_start=today,
            period_end=today,
        ),
        account,
        actor_user_id=user.id,
    )
    if provider.automatic:
        queue.after_commit(session, queue.RUN_TRANSFERS_TASK)
    out = service.courier_payout_out(payout)
    await idempotency.finish(session, claim, status=201, body=out.model_dump(mode="json"))
    return out


# ---------------------------------------------------------------------------
# Weekly


@dataclass
class WeeklyReport:
    run_date: date
    paid_out: int = 0
    # Told to add or correct their payout account.
    without_account: int = 0
    # Nothing to pay: below the minimum, just changed account, already in this run.
    skipped: int = 0
    errors: int = 0


async def _pay_weekly(
    session: AsyncSession,
    provider: PayoutProvider,
    batch_id: uuid.UUID,
    run_date: date,
    party_type: PayoutPartyType,
    party_id: uuid.UUID,
    now: datetime,
    hold_days: int,
    report: WeeklyReport,
) -> None:
    party = await parties.lock(session, party_type, party_id)
    settings = await platform_settings.withdrawal_settings(session)
    money = await money_of(session, party, now, hold_days)
    if (
        not party.approved
        or not party.auto_weekly_payout
        or money.available < settings.min_withdrawal_santim
        or await repository.in_batch(session, batch_id, party_type, party_id)
    ):
        report.skipped += 1
        return
    account = await repository.get_account(session, party_type, party_id)
    try:
        account = _usable_account(party, account, now)
    except WithdrawalsPaused:
        report.skipped += 1
        return
    except (PayoutAccountNotFound, PayoutAccountUnverified):
        # The same event id on a rerun, so they are told once per run.
        notify.account_needed(session, uuid.uuid5(batch_id, str(party_id)), party.user_id)
        report.without_account += 1
        return
    await service.request(
        session,
        Payout(
            party_type=party_type,
            party_id=party_id,
            kind=PayoutKind.WEEKLY,
            batch_id=batch_id,
            provider=provider.name.value,
            amount_santim=money.available,
            period_start=run_date - timedelta(days=7),
            period_end=run_date - timedelta(days=1),
        ),
        account,
        actor_user_id=None,
    )
    report.paid_out += 1


async def run_weekly(
    sessionmaker: async_sessionmaker[AsyncSession],
    provider: PayoutProvider,
    now: datetime,
    hold_days: int,
) -> WeeklyReport:
    """Request a payout of the whole available balance for everyone who has not opted out.

    One transaction per payee: an error with one is logged and the others are
    still paid. Safe to run again for the same Monday: whoever is in the
    batch already is skipped.
    """
    run_date = weekly_run_date(now)
    report = WeeklyReport(run_date)
    async with sessionmaker() as session:
        batch_id = (await repository.get_or_create_batch(session, run_date)).id
        candidates = [
            (party_type, party_id)
            for party_type in PayoutPartyType
            for party_id in await repository.weekly_candidates(session, party_type)
        ]
        await session.commit()
    for party_type, party_id in candidates:
        try:
            async with sessionmaker() as session:
                await _pay_weekly(
                    session,
                    provider,
                    batch_id,
                    run_date,
                    party_type,
                    party_id,
                    now,
                    hold_days,
                    report,
                )
                await session.commit()
        except Exception:
            report.errors += 1
            logger.exception(
                "payouts.weekly_failed_for_party",
                party_type=party_type.value,
                party_id=str(party_id),
            )
    if report.errors == 0:
        async with sessionmaker() as session:
            await repository.finish_batch(session, batch_id, now)
            await session.commit()
    logger.info(
        "payouts.weekly_run",
        run_date=run_date.isoformat(),
        paid_out=report.paid_out,
        without_account=report.without_account,
        skipped=report.skipped,
        errors=report.errors,
    )
    return report


async def list_batches(session: AsyncSession, page: PageParams) -> Page[PayoutBatchOut]:
    rows = await repository.list_batches(session, limit=page.fetch_limit, offset=page.offset)
    return page.build(
        [
            PayoutBatchOut(
                id=row.batch.id,
                run_date=row.batch.run_date,
                finished_at=row.batch.finished_at,
                payout_count=row.payout_count,
                total_santim=row.total_santim,
                open_count=row.open_count,
                failed_count=row.failed_count,
            )
            for row in rows
        ]
    )
