"""The Monday run: everyone's available balance, but for those who opted out or cannot be paid."""

from datetime import UTC, date, datetime, timedelta

import pytest
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.push import FakePushAdapter
from app.core.sms import InMemorySmsAdapter
from app.modules.notifications.models import Notification, NotificationKind
from app.modules.payouts import notify, withdrawals
from app.modules.payouts.models import Payout, PayoutAccount, PayoutBatch, PayoutKind
from app.modules.payouts.providers import ManualProvider
from app.modules.payouts.withdrawals import WeeklyReport
from app.modules.users.models import Language
from tests.conftest import SentTask
from tests.modules.ledger.helpers import balances
from tests.modules.orders.helpers import Parties
from tests.modules.payouts.helpers import COURIER_NET, MERCHANT_NET, add_accounts

Sessions = async_sessionmaker[AsyncSession]


async def run(sessions: Sessions, now: datetime | None = None, hold_days: int = 0) -> WeeklyReport:
    return await withdrawals.run_weekly(
        sessions, ManualProvider(), now or datetime.now(UTC), hold_days
    )


async def all_payouts(session: AsyncSession) -> list[Payout]:
    return list(await session.scalars(select(Payout).order_by(Payout.amount_santim)))


@pytest.mark.usefixtures("earned")
async def test_pays_the_whole_available_balance_once_per_monday(
    db_session: AsyncSession, db_sessionmaker: Sessions, parties: Parties
) -> None:
    await add_accounts(db_session, parties)

    first = await run(db_sessionmaker)
    again = await run(db_sessionmaker)

    assert (first.paid_out, first.errors) == (2, 0)
    assert again.paid_out == 0
    payouts = await all_payouts(db_session)
    assert [p.amount_santim for p in payouts] == [COURIER_NET, MERCHANT_NET]
    assert {p.kind for p in payouts} == {PayoutKind.WEEKLY}
    assert all(p.fee_santim == 0 and p.created_by_admin_id is None for p in payouts)
    batch = await db_session.scalar(select(PayoutBatch))
    assert batch is not None and batch.finished_at is not None
    assert batch.run_date.weekday() == 0
    assert {p.batch_id for p in payouts} == {batch.id}
    assert sum((await balances(db_session)).values()) == 0


@pytest.mark.usefixtures("earned")
async def test_skips_who_switched_it_off_and_who_has_no_verified_account(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    parties: Parties,
    sent_tasks: list[SentTask],
) -> None:
    await add_accounts(db_session, parties)
    parties.merchant.auto_weekly_payout = False
    account = await db_session.scalar(
        select(PayoutAccount).where(PayoutAccount.party_id == parties.courier.id)
    )
    assert account is not None
    account.account_holder_name = "Somebody Else"
    await db_session.flush()

    report = await run(db_sessionmaker)

    assert (report.paid_out, report.without_account) == (0, 1)
    assert await all_payouts(db_session) == []
    # The courier is told to correct the account; the merchant opted out.
    [task] = [t for t in sent_tasks if t.name == notify.NOTIFY_TASK]
    assert task.args[0] == "payout_account_needed"
    assert task.args[2] == str(parties.courier_user.id)


@pytest.mark.usefixtures("earned")
async def test_skips_pending_money_and_a_just_changed_account(
    db_session: AsyncSession, db_sessionmaker: Sessions, parties: Parties
) -> None:
    await add_accounts(db_session, parties)

    held = await run(db_sessionmaker, hold_days=2)
    account = await db_session.scalar(
        select(PayoutAccount).where(PayoutAccount.party_id == parties.courier.id)
    )
    assert account is not None
    account.withdrawals_blocked_until = datetime.now(UTC) + timedelta(hours=1)
    await db_session.flush()
    changed = await run(db_sessionmaker)

    assert held.paid_out == 0
    assert (changed.paid_out, changed.skipped) == (1, 1)
    [payout] = await all_payouts(db_session)
    assert payout.party_id == parties.merchant.id


@pytest.mark.parametrize(
    ("now", "monday"),
    [
        (datetime(2026, 12, 28, 6, 0, tzinfo=UTC), date(2026, 12, 28)),
        # A late run still belongs to its Monday; late Sunday evening UTC is Monday in Adama.
        (datetime(2026, 12, 30, 6, 0, tzinfo=UTC), date(2026, 12, 28)),
        (datetime(2027, 1, 3, 21, 30, tzinfo=UTC), date(2027, 1, 4)),
    ],
)
def test_run_date(now: datetime, monday: date) -> None:
    assert withdrawals.weekly_run_date(now) == monday


# ---------------------------------------------------------------------------
# Telling the payee


async def test_a_payout_message_is_pushed_and_texted_once(
    db_session: AsyncSession, db_sessionmaker: Sessions, parties: Parties, redis: Redis
) -> None:
    parties.courier_user.preferred_language = Language.EN
    await db_session.flush()
    sms = InMemorySmsAdapter()
    push = FakePushAdapter()
    payout_id = parties.courier.id  # any id

    async def send() -> bool:
        return await notify.send(
            db_sessionmaker,
            redis,
            push,
            sms,
            datetime.now(UTC),
            kind=NotificationKind.PAYOUT_PAID,
            event_id=payout_id,
            user_id=parties.courier_user.id,
            amount_santim=15_050,
            detail="TB-1",
            payout_id=str(payout_id),
        )

    assert (await send(), await send()) == (True, False)
    [message] = sms.outbox
    assert message.phone == parties.courier_user.phone
    assert message.text == "AdamaGo sent you ETB 150.50. Reference: TB-1."
    [row] = list(
        await db_session.scalars(
            select(Notification).where(Notification.user_id == parties.courier_user.id)
        )
    )
    assert row.kind == "payout_paid" and row.data["payout_id"] == str(payout_id)


async def test_a_message_to_a_deleted_user_is_dropped(
    db_sessionmaker: Sessions, parties: Parties, redis: Redis
) -> None:
    sent = await notify.send(
        db_sessionmaker,
        redis,
        FakePushAdapter(),
        InMemorySmsAdapter(),
        datetime.now(UTC),
        kind=NotificationKind.PAYOUT_FAILED,
        event_id=parties.courier.id,
        user_id=parties.courier.id,
        amount_santim=100,
        detail="",
        payout_id="",
    )

    assert sent is False
