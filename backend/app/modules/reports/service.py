"""Admin reports and their CSV exports.

Reports cover local days (Africa/Addis_Ababa) ``from_date`` to ``to_date``
inclusive, at most ``MAX_RANGE_DAYS``. Order-based reports (sales,
merchants, couriers, cancellations) count orders by the day they were
placed; ledger-based ones (commission, settlement) by the day the entry was
booked, so they match the balances and payouts.

An export of a range up to ``SYNC_EXPORT_MAX_DAYS`` is generated in the
request; a longer one is queued for the Celery worker (``tasks``). Either way
the CSV lands in the private bucket and is downloaded through a presigned URL.
"""

import csv
import io
import re
import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable
from datetime import date, datetime, timedelta
from typing import Any, Final, get_args

import structlog
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ExternalServiceError
from app.core.pagination import Page, PageParams
from app.core.storage import Bucket, Storage
from app.modules.audit.dependencies import AdminActor
from app.modules.audit.errors import InvalidDateRange
from app.modules.ledger.service import local_range_utc
from app.modules.orders.models import ActorRole, OrderStatus
from app.modules.payouts.models import PayoutPartyType
from app.modules.reports import repository
from app.modules.reports.errors import ExportNotFound, ReportRangeTooLong
from app.modules.reports.models import ERROR_MAX_LENGTH, ExportStatus, ReportExport, ReportKind
from app.modules.reports.schemas import (
    CancellationRowOut,
    CancellationsReportOut,
    CommissionReportOut,
    CommissionRowOut,
    CourierPerformanceOut,
    CouriersReportOut,
    ExportCreateIn,
    ExportOut,
    Granularity,
    MerchantPerformanceOut,
    MerchantsReportOut,
    ParcelsReportOut,
    ParcelsRowOut,
    SalesReportOut,
    SalesRowOut,
    SettlementReportOut,
    SettlementRowOut,
)

logger = structlog.get_logger(__name__)

MAX_RANGE_DAYS: Final = 366
SYNC_EXPORT_MAX_DAYS: Final = 31
EXPORT_BUCKET: Final[Bucket] = "private"
EXPORT_KEY_PREFIX: Final = "report-exports"
EXPORT_URL_EXPIRES_SECONDS: Final = 300
GENERATE_EXPORT_TASK: Final = "reports.generate_export"
# A machine code such as OUT_OF_STOCK or PAYMENT_TIMEOUT; anything else was typed by a person.
_REASON_CODE = re.compile(r"^[A-Z][A-Z0-9_]*$")
_NIL = uuid.UUID(int=0)

# Queue the generation of an export once the transaction commits.
ExportEnqueuer = Callable[[AsyncSession, uuid.UUID], None]


def check_range(from_date: date, to_date: date) -> tuple[datetime, datetime]:
    """The UTC bounds of the local days; 422 for a reversed or too long range."""
    if from_date > to_date:
        raise InvalidDateRange()
    if (to_date - from_date).days + 1 > MAX_RANGE_DAYS:
        raise ReportRangeTooLong(details={"max_days": MAX_RANGE_DAYS})
    return local_range_utc(from_date, to_date)


# ---------------------------------------------------------------------------
# Sales


def _bucket_start(day: date, granularity: Granularity) -> date:
    match granularity:
        case Granularity.DAY:
            return day
        case Granularity.WEEK:
            return day - timedelta(days=day.weekday())
        case Granularity.MONTH:
            return day.replace(day=1)


def _next_bucket(start: date, granularity: Granularity) -> date:
    match granularity:
        case Granularity.DAY:
            return start + timedelta(days=1)
        case Granularity.WEEK:
            return start + timedelta(days=7)
        case Granularity.MONTH:
            return (start.replace(day=28) + timedelta(days=4)).replace(day=1)


_SALES_FIELDS = tuple(f for f in SalesRowOut.model_fields if f != "period_start")


async def sales_report(
    session: AsyncSession, from_date: date, to_date: date, granularity: Granularity
) -> SalesReportOut:
    start, end = check_range(from_date, to_date)
    found = {
        row.period_start: row
        for row in await repository.sales(session, start, end, granularity.value)
    }
    rows = []
    bucket = _bucket_start(from_date, granularity)
    while bucket <= to_date:
        row = found.get(bucket)
        rows.append(
            SalesRowOut(
                period_start=bucket,
                **{f: int(getattr(row, f)) if row is not None else 0 for f in _SALES_FIELDS},
            )
        )
        bucket = _next_bucket(bucket, granularity)
    totals = SalesRowOut(
        period_start=from_date, **{f: sum(getattr(r, f) for r in rows) for f in _SALES_FIELDS}
    )
    return SalesReportOut(
        from_date=from_date, to_date=to_date, granularity=granularity, rows=rows, totals=totals
    )


# ---------------------------------------------------------------------------
# Parcels (AdamaGo Send)

_PARCEL_FIELDS = tuple(f for f in ParcelsRowOut.model_fields if f != "period_start")


async def parcels_report(
    session: AsyncSession, from_date: date, to_date: date, granularity: Granularity
) -> ParcelsReportOut:
    """Parcels by the bucket they were created in: counts by outcome and their money."""
    start, end = check_range(from_date, to_date)
    found = {
        row.period_start: row
        for row in await repository.parcels(session, start, end, granularity.value)
    }
    rows = []
    bucket = _bucket_start(from_date, granularity)
    while bucket <= to_date:
        row = found.get(bucket)
        rows.append(
            ParcelsRowOut(
                period_start=bucket,
                **{f: int(getattr(row, f)) if row is not None else 0 for f in _PARCEL_FIELDS},
            )
        )
        bucket = _next_bucket(bucket, granularity)
    totals = ParcelsRowOut(
        period_start=from_date, **{f: sum(getattr(r, f) for r in rows) for f in _PARCEL_FIELDS}
    )
    return ParcelsReportOut(
        from_date=from_date, to_date=to_date, granularity=granularity, rows=rows, totals=totals
    )


# ---------------------------------------------------------------------------
# Merchants and couriers


def _rounded_average(total: int, count: int) -> int:
    return (total + count // 2) // count if count else 0


async def merchants_report(
    session: AsyncSession, from_date: date, to_date: date
) -> MerchantsReportOut:
    start, end = check_range(from_date, to_date)
    rows = await repository.merchants(session, start, end)
    return MerchantsReportOut(
        from_date=from_date,
        to_date=to_date,
        rows=[
            MerchantPerformanceOut(
                merchant_id=r.merchant_id,
                merchant_name=r.merchant_name,
                paid_orders=r.paid_orders,
                delivered_orders=r.delivered_orders,
                rejected_orders=r.rejected_orders,
                cancelled_orders=r.cancelled_orders,
                failed_orders=r.failed_orders,
                gmv_santim=int(r.gmv_santim),
                commission_santim=int(r.commission_santim),
                average_order_santim=_rounded_average(
                    int(r.delivered_total_santim), r.delivered_orders
                ),
            )
            for r in rows
        ],
    )


async def couriers_report(
    session: AsyncSession, from_date: date, to_date: date
) -> CouriersReportOut:
    start, end = check_range(from_date, to_date)
    deliveries = {r.courier_id: r for r in await repository.courier_deliveries(session, start, end)}
    offers = {r.courier_id: r for r in await repository.courier_offers(session, start, end)}
    names = await repository.courier_names(session, set(deliveries) | set(offers))
    rows = []
    for courier_id in set(deliveries) | set(offers):
        d, o = deliveries.get(courier_id), offers.get(courier_id)
        average = d.average_delivery_minutes if d is not None else None
        rows.append(
            CourierPerformanceOut(
                courier_id=courier_id,
                courier_name=names.get(courier_id, ""),
                offers=o.offers if o else 0,
                offers_accepted=o.offers_accepted if o else 0,
                offers_declined=o.offers_declined if o else 0,
                offers_expired=o.offers_expired if o else 0,
                delivered_orders=d.delivered_orders if d else 0,
                failed_orders=d.failed_orders if d else 0,
                earnings_santim=int(d.earnings_santim) if d else 0,
                average_delivery_minutes=round(float(average), 1) if average is not None else None,
            )
        )
    rows.sort(key=lambda r: (-r.delivered_orders, -r.offers, r.courier_name, r.courier_id))
    return CouriersReportOut(from_date=from_date, to_date=to_date, rows=rows)


# ---------------------------------------------------------------------------
# Cancellations


def reason_code(reason: str | None) -> str | None:
    """The machine code of a stored reason, or None for words a person typed."""
    if reason is None:
        return None
    return reason if _REASON_CODE.match(reason) else None


async def cancellations_report(
    session: AsyncSession, from_date: date, to_date: date
) -> CancellationsReportOut:
    start, end = check_range(from_date, to_date)
    grouped: dict[tuple[OrderStatus, ActorRole, str | None, bool], list[int]] = defaultdict(
        lambda: [0, 0]
    )
    for r in await repository.cancellations(session, start, end):
        entry = grouped[(r.status, r.actor_role, reason_code(r.reason), bool(r.paid))]
        entry[0] += r.orders
        entry[1] += int(r.total_santim)
    rows = [
        CancellationRowOut(
            status=status,
            actor_role=role,
            reason_code=code,
            paid=paid,
            orders=orders,
            total_santim=total,
        )
        for (status, role, code, paid), (orders, total) in grouped.items()
    ]
    rows.sort(key=lambda r: (-r.orders, r.status.value, r.actor_role.value, r.reason_code or ""))
    return CancellationsReportOut(
        from_date=from_date,
        to_date=to_date,
        rows=rows,
        total_orders=sum(r.orders for r in rows),
    )


# ---------------------------------------------------------------------------
# Commission and settlement


def _rate_bps(commission: int, gmv: int) -> int:
    return commission * 10_000 // gmv if gmv else 0


async def commission_report(
    session: AsyncSession, from_date: date, to_date: date
) -> CommissionReportOut:
    start, end = check_range(from_date, to_date)
    rows = [
        CommissionRowOut(
            merchant_id=r.merchant_id,
            merchant_name=r.merchant_name,
            orders=r.orders,
            gmv_santim=int(r.gmv_santim),
            commission_santim=int(r.commission_santim),
            effective_rate_bps=_rate_bps(int(r.commission_santim), int(r.gmv_santim)),
        )
        for r in await repository.commission(session, start, end)
    ]
    gmv = sum(r.gmv_santim for r in rows)
    commission = sum(r.commission_santim for r in rows)
    return CommissionReportOut(
        from_date=from_date,
        to_date=to_date,
        rows=rows,
        totals=CommissionRowOut(
            merchant_id=_NIL,
            merchant_name="",
            orders=sum(r.orders for r in rows),
            gmv_santim=gmv,
            commission_santim=commission,
            effective_rate_bps=_rate_bps(commission, gmv),
        ),
    )


async def settlement_report(
    session: AsyncSession, from_date: date, to_date: date, party_type: PayoutPartyType
) -> SettlementReportOut:
    start, end = check_range(from_date, to_date)
    rows = await repository.settlement(session, party_type, start, end)
    prefix = f"{party_type.value}:"
    ids = {uuid.UUID(r.account.removeprefix(prefix)) for r in rows}
    names = (
        await repository.merchant_names(session, ids)
        if party_type == PayoutPartyType.MERCHANT
        else await repository.courier_names(session, ids)
    )
    out = []
    for r in rows:
        party_id = uuid.UUID(r.account.removeprefix(prefix))
        out.append(
            SettlementRowOut(
                party_type=party_type,
                party_id=party_id,
                name=names.get(party_id, ""),
                opening_balance_santim=int(r.opening_balance_santim),
                earned_santim=int(r.earned_santim),
                refunds_santim=int(r.refunds_santim),
                adjustments_santim=int(r.adjustments_santim),
                payouts_santim=int(r.payouts_santim),
                closing_balance_santim=int(r.closing_balance_santim),
            )
        )
    return SettlementReportOut(
        from_date=from_date, to_date=to_date, party_type=party_type, rows=out
    )


# ---------------------------------------------------------------------------
# CSV


def format_etb(santim: int) -> str:
    """Integer santim as an exact ETB decimal string, e.g. -1205 -> "-12.05" (no float)."""
    sign = "-" if santim < 0 else ""
    whole, cents = divmod(abs(santim), 100)
    return f"{sign}{whole}.{cents:02d}"


def _column(name: str) -> str:
    return name.removesuffix("_santim") + "_etb" if name.endswith("_santim") else name


def _cell(name: str, value: Any) -> str:
    if value is None:
        return ""
    if name.endswith("_santim"):
        return format_etb(int(value))
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def to_table(report: BaseModel) -> tuple[list[str], list[list[str]]]:
    """The report's rows, plus its totals (if any) as a last row labelled "total"."""
    row_type: type[BaseModel] = get_args(type(report).model_fields["rows"].annotation)[0]
    fields = list(row_type.model_fields)
    dumped = report.model_dump(mode="json")
    table = [[_cell(f, row[f]) for f in fields] for row in dumped["rows"]]
    totals = dumped.get("totals")
    if totals is not None:
        last = [_cell(f, totals[f]) for f in fields]
        # The first column is the bucket or the party, meaningless for the totals.
        last[0] = "total"
        if "merchant_name" in fields:
            last[fields.index("merchant_name")] = ""
        table.append(last)
    return [_column(f) for f in fields], table


def to_csv(header: list[str], rows: Iterable[list[str]]) -> bytes:
    """UTF-8 with a BOM, so spreadsheet apps read Amharic names correctly."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(header)
    writer.writerows(rows)
    return ("﻿" + buffer.getvalue()).encode("utf-8")


# ---------------------------------------------------------------------------
# Running a report from export parameters


async def run_report(session: AsyncSession, kind: ReportKind, params: dict[str, str]) -> BaseModel:
    from_date = date.fromisoformat(params["from_date"])
    to_date = date.fromisoformat(params["to_date"])
    match kind:
        case ReportKind.SALES:
            granularity = Granularity(params.get("granularity", Granularity.DAY.value))
            return await sales_report(session, from_date, to_date, granularity)
        case ReportKind.MERCHANTS:
            return await merchants_report(session, from_date, to_date)
        case ReportKind.COURIERS:
            return await couriers_report(session, from_date, to_date)
        case ReportKind.CANCELLATIONS:
            return await cancellations_report(session, from_date, to_date)
        case ReportKind.COMMISSION:
            return await commission_report(session, from_date, to_date)
        case ReportKind.SETTLEMENT:
            party_type = PayoutPartyType(params["party_type"])
            return await settlement_report(session, from_date, to_date, party_type)


# ---------------------------------------------------------------------------
# Exports


def _export_params(data: ExportCreateIn) -> dict[str, str]:
    params = {"from_date": data.from_date.isoformat(), "to_date": data.to_date.isoformat()}
    if data.report == ReportKind.SALES:
        params["granularity"] = (data.granularity or Granularity.DAY).value
    if data.party_type is not None:
        params["party_type"] = data.party_type.value
    return params


def export_out(storage: Storage, export: ReportExport) -> ExportOut:
    ready = export.status == ExportStatus.READY and export.object_key is not None
    return ExportOut(
        id=export.id,
        report=ReportKind(export.report),
        params=export.params,
        status=ExportStatus(export.status),
        row_count=export.row_count,
        error=export.error,
        download_url=(
            storage.presign_get(
                EXPORT_BUCKET, export.object_key, expires_in=EXPORT_URL_EXPIRES_SECONDS
            )
            if ready and export.object_key is not None
            else None
        ),
        download_url_expires_in=EXPORT_URL_EXPIRES_SECONDS if ready else None,
        created_at=export.created_at,
        finished_at=export.finished_at,
    )


def _file_name(export: ReportExport) -> str:
    extra = export.params.get("granularity") or export.params.get("party_type")
    parts = [export.report, *([extra] if extra else []), export.params["from_date"]]
    return "_".join([*parts, export.params["to_date"]]) + ".csv"


async def generate(
    session: AsyncSession, storage: Storage, export: ReportExport, now: datetime
) -> None:
    """Run the report, upload the CSV and mark the export ready (or failed on a storage error).

    Idempotent: the object is overwritten whole under a key fixed by the export id.
    """
    export.status = ExportStatus.RUNNING.value
    export.started_at = now
    report = await run_report(session, ReportKind(export.report), export.params)
    header, rows = to_table(report)
    key = f"{EXPORT_KEY_PREFIX}/{export.id}.csv"
    try:
        await storage.put_object(
            EXPORT_BUCKET,
            key,
            to_csv(header, rows),
            content_type="text/csv; charset=utf-8",
            content_disposition=f'attachment; filename="{_file_name(export)}"',
        )
    except ExternalServiceError as exc:
        export.status = ExportStatus.FAILED.value
        export.error = exc.message[:ERROR_MAX_LENGTH]
        export.finished_at = now
        await repository.save(session)
        logger.warning("report_export.failed", export_id=str(export.id), report=export.report)
        return
    export.object_key = key
    export.row_count = len(rows)
    export.status = ExportStatus.READY.value
    export.finished_at = now
    await repository.save(session)
    logger.info(
        "report_export.ready", export_id=str(export.id), report=export.report, rows=len(rows)
    )


async def create_export(
    session: AsyncSession,
    storage: Storage,
    enqueue: ExportEnqueuer,
    actor: AdminActor,
    data: ExportCreateIn,
    now: datetime,
) -> ExportOut:
    """Generate the CSV now for a short range, or queue it for the worker."""
    check_range(data.from_date, data.to_date)
    export = await repository.add_export(
        session,
        ReportExport(
            requested_by=actor.user.id,
            report=data.report.value,
            params=_export_params(data),
            status=ExportStatus.PENDING.value,
        ),
    )
    if (data.to_date - data.from_date).days + 1 <= SYNC_EXPORT_MAX_DAYS:
        await generate(session, storage, export, now)
    else:
        enqueue(session, export.id)
    return export_out(storage, export)


async def generate_queued(
    session: AsyncSession, storage: Storage, export_id: uuid.UUID, now: datetime
) -> bool:
    """The worker's job: generate a pending export once. False if there is nothing to do."""
    export = await repository.lock_export(session, export_id)
    if export is None or export.status != ExportStatus.PENDING.value:
        return False
    await generate(session, storage, export, now)
    return True


async def get_export(
    session: AsyncSession, storage: Storage, actor: AdminActor, export_id: uuid.UUID
) -> ExportOut:
    """One of the caller's exports; another admin's is 404 like a missing one."""
    export = await repository.get_export(session, export_id)
    if export is None or export.requested_by != actor.user.id:
        raise ExportNotFound(details={"export_id": str(export_id)})
    return export_out(storage, export)


async def list_exports(
    session: AsyncSession, storage: Storage, actor: AdminActor, page: PageParams
) -> Page[ExportOut]:
    rows = await repository.list_exports(
        session, actor.user.id, limit=page.fetch_limit, offset=page.offset
    )
    return page.build([export_out(storage, e) for e in rows])
