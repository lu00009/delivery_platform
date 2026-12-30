"""Funds check: do the open payouts fit in the platform's bank account?

The app cannot see the bank account, so finance enters what is in it. Payouts
paid since that report are taken off, and what is left is compared with the
payouts requested or being sent.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.dependencies import AdminActor
from app.modules.audit.service import record_admin_action
from app.modules.payouts import parties, repository
from app.modules.payouts.models import PlatformFundsReport
from app.modules.payouts.schemas import FundsCheckOut, FundsReportIn


async def check(session: AsyncSession) -> FundsCheckOut:
    count, needed = await repository.open_to_send(session)
    latest = await repository.latest_funds_report(session)
    if latest is None:
        return FundsCheckOut(
            open_count=count,
            open_santim=needed,
            bank_balance_santim=None,
            reported_at=None,
            reported_by=None,
            paid_since_santim=0,
            shortfall_santim=None,
        )
    report, admin = latest
    paid = await repository.paid_since(session, report.created_at)
    return FundsCheckOut(
        open_count=count,
        open_santim=needed,
        bank_balance_santim=report.balance_santim,
        reported_at=report.created_at,
        reported_by=parties.user_label(admin),
        paid_since_santim=paid,
        shortfall_santim=max(needed - (report.balance_santim - paid), 0),
    )


async def report(session: AsyncSession, actor: AdminActor, data: FundsReportIn) -> FundsCheckOut:
    """Record what finance says is in the bank account. Audited."""
    row = await repository.add_funds_report(
        session,
        PlatformFundsReport(
            balance_santim=data.balance_santim,
            note=data.note,
            reported_by_admin_id=actor.user.id,
        ),
    )
    await record_admin_action(
        session,
        actor,
        action="platform_funds.report",
        entity_type="platform_funds_report",
        entity_id=row.id,
        before=None,
        after={"balance_santim": row.balance_santim, "note": row.note},
    )
    return await check(session)
