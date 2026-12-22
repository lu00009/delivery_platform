import uuid
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ErrorResponse
from app.core.pagination import Page, PageParamsDep
from app.core.storage import StorageDep
from app.db.session import SessionDep
from app.modules.admins.dependencies import ReportsView
from app.modules.browse.router import NowDep
from app.modules.payments import queue
from app.modules.payouts.models import PayoutPartyType
from app.modules.reports import service
from app.modules.reports.models import ExportStatus
from app.modules.reports.schemas import (
    CancellationsReportOut,
    CommissionReportOut,
    CouriersReportOut,
    ExportCreateIn,
    ExportOut,
    Granularity,
    MerchantsReportOut,
    ParcelsReportOut,
    SalesReportOut,
    SettlementReportOut,
)

admin_router = APIRouter(prefix="/admin/reports", tags=["admin: reports"])

FromDate = Annotated[date, Query(description="First local day (Africa/Addis_Ababa), inclusive.")]
ToDate = Annotated[
    date, Query(description="Last local day, inclusive; at most 366 days after from_date.")
]
_REPORT_ERRORS: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorResponse} for code in (401, 403, 422)
}


def _enqueue_after_commit(session: AsyncSession, export_id: uuid.UUID) -> None:
    # The payments module's after-commit queue is generic: the task is sent
    # only once the export row is committed, so the worker always finds it.
    queue.after_commit(session, service.GENERATE_EXPORT_TASK, str(export_id))


def get_export_enqueuer() -> service.ExportEnqueuer:
    return _enqueue_after_commit


EnqueuerDep = Annotated[service.ExportEnqueuer, Depends(get_export_enqueuer)]


@admin_router.get("/sales", response_model=SalesReportOut, responses=_REPORT_ERRORS)
async def sales(
    _: ReportsView,
    session: SessionDep,
    from_date: FromDate,
    to_date: ToDate,
    granularity: Granularity = Granularity.DAY,
) -> SalesReportOut:
    """Orders and delivered money per day, week (from Monday) or month of the order date.

    422 ``INVALID_DATE_RANGE`` or ``REPORT_RANGE_TOO_LONG`` (over 366 days).
    """
    return await service.sales_report(session, from_date, to_date, granularity)


@admin_router.get("/parcels", response_model=ParcelsReportOut, responses=_REPORT_ERRORS)
async def parcels(
    _: ReportsView,
    session: SessionDep,
    from_date: FromDate,
    to_date: ToDate,
    granularity: Granularity = Granularity.DAY,
) -> ParcelsReportOut:
    """AdamaGo Send by the day (week, month) parcels were created: paid, delivered, returned,
    cancelled, refused and failed counts, revenue and its split, cancellation fees."""
    return await service.parcels_report(session, from_date, to_date, granularity)


@admin_router.get("/merchants", response_model=MerchantsReportOut, responses=_REPORT_ERRORS)
async def merchants(
    _: ReportsView, session: SessionDep, from_date: FromDate, to_date: ToDate
) -> MerchantsReportOut:
    """Per merchant: paid orders placed in the range and how they ended, GMV and commission."""
    return await service.merchants_report(session, from_date, to_date)


@admin_router.get("/couriers", response_model=CouriersReportOut, responses=_REPORT_ERRORS)
async def couriers(
    _: ReportsView, session: SessionDep, from_date: FromDate, to_date: ToDate
) -> CouriersReportOut:
    """Per courier: offers made in the range and their answers, deliveries, earnings, speed."""
    return await service.couriers_report(session, from_date, to_date)


@admin_router.get("/cancellations", response_model=CancellationsReportOut, responses=_REPORT_ERRORS)
async def cancellations(
    _: ReportsView, session: SessionDep, from_date: FromDate, to_date: ToDate
) -> CancellationsReportOut:
    """Orders placed in the range that were cancelled, rejected or failed, grouped by reason."""
    return await service.cancellations_report(session, from_date, to_date)


@admin_router.get("/commission", response_model=CommissionReportOut, responses=_REPORT_ERRORS)
async def commission(
    _: ReportsView, session: SessionDep, from_date: FromDate, to_date: ToDate
) -> CommissionReportOut:
    """Commission booked in the ledger in the range, per merchant."""
    return await service.commission_report(session, from_date, to_date)


@admin_router.get("/settlement", response_model=SettlementReportOut, responses=_REPORT_ERRORS)
async def settlement(
    _: ReportsView,
    session: SessionDep,
    from_date: FromDate,
    to_date: ToDate,
    party_type: PayoutPartyType,
) -> SettlementReportOut:
    """Per merchant or courier: opening balance, movements by kind and closing balance."""
    return await service.settlement_report(session, from_date, to_date, party_type)


@admin_router.post(
    "/exports",
    response_model=ExportOut,
    status_code=status.HTTP_201_CREATED,
    responses={202: {"model": ExportOut}, **_REPORT_ERRORS},
)
async def create_export(
    body: ExportCreateIn,
    actor: ReportsView,
    session: SessionDep,
    storage: StorageDep,
    enqueue: EnqueuerDep,
    now: NowDep,
    response: Response,
) -> ExportOut:
    """A CSV of one report. Money columns are ETB with two decimals.

    Up to 31 days: generated now, 201 with ``status`` ``ready`` and a
    ``download_url`` (``failed`` if storage refused it). Longer: 202
    ``pending``, generated by the worker; poll ``GET /exports/{id}``.
    """
    out = await service.create_export(session, storage, enqueue, actor, body, now)
    if out.status == ExportStatus.PENDING:
        response.status_code = status.HTTP_202_ACCEPTED
    return out


@admin_router.get("/exports", response_model=Page[ExportOut], responses=_REPORT_ERRORS)
async def list_exports(
    actor: ReportsView, session: SessionDep, storage: StorageDep, page: PageParamsDep
) -> Page[ExportOut]:
    """The caller's exports, newest first."""
    return await service.list_exports(session, storage, actor, page)


@admin_router.get(
    "/exports/{export_id}",
    response_model=ExportOut,
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 422)},
)
async def get_export(
    export_id: uuid.UUID, actor: ReportsView, session: SessionDep, storage: StorageDep
) -> ExportOut:
    """One of the caller's exports; when ``ready``, a fresh ``download_url`` (5 minutes)."""
    return await service.get_export(session, storage, actor, export_id)
