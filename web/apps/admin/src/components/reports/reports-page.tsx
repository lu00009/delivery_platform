"use client";

import { Notice } from "@adamago/ui/components/notice";
import { type Schemas, unwrap } from "@adamago/api-client";
import { Skeleton } from "@adamago/ui/components/skeleton";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { DateFilter, FilterBar, SelectFilter } from "@/components/filters";
import { PageHeader } from "@/components/page-header";
import { QueryError } from "@/components/query-state";
import { UrlTabs, useUrlTab } from "@/components/url-tabs";
import { api } from "@/lib/api";
import { addDays, formatBps, formatCount, formatDate, formatSantim, todayLocal } from "@/lib/format";
import { oneOf, useUrlState } from "@/lib/url-state";

import { ExportPanel } from "./export-panel";
import { type ReportColumn, ReportTable } from "./report-table";

type Report = Schemas["ReportKind"];
type Granularity = Schemas["Granularity"];
type PartyType = Schemas["PayoutPartyType"];

const REPORTS = ["sales", "merchants", "couriers", "cancellations", "commission", "settlement"] as const;
/** The tabs: every exportable report, then parcels (AdamaGo Send; shown only, not exported). */
const TABS = [...REPORTS, "parcels"] as const;
const GRANULARITIES: Granularity[] = ["day", "week", "month"];
const PARTY_TYPES: PartyType[] = ["merchant", "courier"];
/** The API refuses longer ranges (REPORT_RANGE_TOO_LONG). */
export const MAX_RANGE_DAYS = 366;
const DEFAULT_DAYS = 30;
const DATE = /^\d{4}-\d{2}-\d{2}$/;

function daysBetween(from: string, to: string): number {
  return Math.round((Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 86_400_000) + 1;
}

export interface ReportParams {
  report: Report;
  from_date: string;
  to_date: string;
  granularity: Granularity;
  party_type: PartyType;
}

export function ReportsPage() {
  const t = useTranslations("reports");
  const tab = useUrlTab(TABS);
  // The parcels tab reads only the dates and granularity of the params (it has no export).
  const report: Report = tab === "parcels" ? "sales" : tab;
  const { get } = useUrlState();
  const today = todayLocal();
  const fromRaw = get("from_date");
  const toRaw = get("to_date");
  const params: ReportParams = {
    report,
    from_date: fromRaw && DATE.test(fromRaw) ? fromRaw : addDays(today, -(DEFAULT_DAYS - 1)),
    to_date: toRaw && DATE.test(toRaw) ? toRaw : today,
    granularity: oneOf(get("granularity"), GRANULARITIES) ?? "day",
    party_type: oneOf(get("party_type"), PARTY_TYPES) ?? "merchant",
  };
  const days = daysBetween(params.from_date, params.to_date);
  const rangeError = days < 1 ? t("rangeReversed") : days > MAX_RANGE_DAYS ? t("rangeTooLong", { max: MAX_RANGE_DAYS }) : null;

  return (
    <>
      <PageHeader title={t("title")} description={t("subtitle")} />
      <UrlTabs tabs={TABS} label={t("tabs")} tabLabel={(value) => t(`report.${value}`)} />
      <FilterBar>
        <DateFilter name="from_date" label={t("from")} />
        <DateFilter name="to_date" label={t("to")} />
        {tab === "sales" || tab === "parcels" ? (
          <SelectFilter
            name="granularity"
            label={t("granularity")}
            allLabel={t("by.day")}
            options={GRANULARITIES.filter((g) => g !== "day").map((g) => ({ value: g, label: t(`by.${g}`) }))}
          />
        ) : null}
        {tab === "settlement" ? (
          <SelectFilter
            name="party_type"
            label={t("partyType")}
            allLabel={t("merchants")}
            options={[{ value: "courier", label: t("couriers") }]}
          />
        ) : null}
      </FilterBar>
      <p className="text-body-sm text-text-secondary">
        {t("range", { from: formatDate(params.from_date), to: formatDate(params.to_date), days })}
      </p>
      {rangeError ? (
        <Notice role="alert" tone="error">
          {rangeError}
        </Notice>
      ) : tab === "parcels" ? (
        <ParcelsReport params={params} />
      ) : (
        <>
          <ExportPanel params={params} />
          <ReportBody params={params} />
        </>
      )}
    </>
  );
}

function ReportBody({ params }: { params: ReportParams }) {
  switch (params.report) {
    case "sales":
      return <SalesReport params={params} />;
    case "merchants":
      return <MerchantsReport params={params} />;
    case "couriers":
      return <CouriersReport params={params} />;
    case "cancellations":
      return <CancellationsReport params={params} />;
    case "commission":
      return <CommissionReport params={params} />;
    case "settlement":
      return <SettlementReport params={params} />;
  }
}

/** Loading, error and data states of one report query. */
function Loaded<T>({ query, children }: { query: { data: T | undefined; isPending: boolean; error: unknown; refetch: () => unknown }; children: (data: T) => ReactNode }) {
  const t = useTranslations("reports");
  if (query.isPending) {
    return (
      <div role="status" className="flex flex-col gap-2">
        <span className="sr-only">{t("loading")}</span>
        <Skeleton className="h-10" />
        <Skeleton className="h-40" />
      </div>
    );
  }
  if (query.data === undefined) return <QueryError error={query.error} onRetry={() => void query.refetch()} />;
  return children(query.data);
}

const money = (value: number) => formatSantim(value);
const count = (value: number) => formatCount(value);

function SalesReport({ params }: { params: ReportParams }) {
  const t = useTranslations("reports");
  const query = useQuery({
    queryKey: ["admin", "reports", "sales", params.from_date, params.to_date, params.granularity],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/admin/reports/sales", {
          params: { query: { from_date: params.from_date, to_date: params.to_date, granularity: params.granularity } },
        }),
      ),
    placeholderData: keepPreviousData,
  });
  type Row = Schemas["SalesRowOut"];
  const columns: ReportColumn<Row>[] = [
    { key: "period", header: t("col.period"), cell: (r) => formatDate(r.period_start) },
    { key: "paid", header: t("col.paidOrders"), numeric: true, cell: (r) => count(r.paid_orders) },
    { key: "delivered", header: t("col.delivered"), numeric: true, cell: (r) => count(r.delivered_orders) },
    { key: "cancelled", header: t("col.cancelled"), numeric: true, cell: (r) => count(r.cancelled_orders) },
    { key: "gmv", header: t("col.gmv"), numeric: true, cell: (r) => money(r.gmv_santim) },
    { key: "delivery", header: t("col.deliveryFees"), numeric: true, cell: (r) => money(r.delivery_fee_santim) },
    { key: "service", header: t("col.serviceFees"), numeric: true, cell: (r) => money(r.service_fee_santim) },
    { key: "discount", header: t("col.discounts"), numeric: true, cell: (r) => money(r.discount_santim) },
    { key: "total", header: t("col.total"), numeric: true, cell: (r) => money(r.total_santim) },
    { key: "commission", header: t("col.commission"), numeric: true, cell: (r) => money(r.commission_santim) },
    { key: "courier", header: t("col.courierEarnings"), numeric: true, cell: (r) => money(r.courier_earning_santim) },
  ];
  return (
    <Loaded query={query}>
      {(data) => (
        <ReportTable
          caption={t("report.sales")}
          columns={columns}
          rows={data.rows}
          totals={data.totals}
          totalLabel={t("total")}
          rowKey={(r) => r.period_start}
          emptyText={t("empty")}
        />
      )}
    </Loaded>
  );
}

function ParcelsReport({ params }: { params: ReportParams }) {
  const t = useTranslations("reports");
  const query = useQuery({
    queryKey: ["admin", "reports", "parcels", params.from_date, params.to_date, params.granularity],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/admin/reports/parcels", {
          params: { query: { from_date: params.from_date, to_date: params.to_date, granularity: params.granularity } },
        }),
      ),
    placeholderData: keepPreviousData,
  });
  type Row = Schemas["ParcelsRowOut"];
  const columns: ReportColumn<Row>[] = [
    { key: "period", header: t("col.period"), cell: (r) => formatDate(r.period_start) },
    { key: "paid", header: t("col.paidParcels"), numeric: true, cell: (r) => count(r.paid_parcels) },
    { key: "delivered", header: t("col.delivered"), numeric: true, cell: (r) => count(r.delivered_parcels) },
    { key: "returned", header: t("col.returned"), numeric: true, cell: (r) => count(r.returned_parcels) },
    { key: "cancelled", header: t("col.cancelled"), numeric: true, cell: (r) => count(r.cancelled_parcels) },
    { key: "refused", header: t("col.refused"), numeric: true, cell: (r) => count(r.refused_parcels) },
    { key: "failed", header: t("col.failed"), numeric: true, cell: (r) => count(r.failed_parcels) },
    { key: "revenue", header: t("col.parcelRevenue"), numeric: true, cell: (r) => money(r.revenue_santim) },
    { key: "commission", header: t("col.commission"), numeric: true, cell: (r) => money(r.commission_santim) },
    { key: "courier", header: t("col.courierEarnings"), numeric: true, cell: (r) => money(r.courier_earning_santim) },
    {
      key: "fees",
      header: t("col.cancellationFees"),
      numeric: true,
      cell: (r) => money(r.cancellation_fee_santim),
    },
  ];
  return (
    <Loaded query={query}>
      {(data) => (
        <ReportTable
          caption={t("report.parcels")}
          columns={columns}
          rows={data.rows}
          totals={data.totals}
          totalLabel={t("total")}
          rowKey={(r) => r.period_start}
          emptyText={t("empty")}
        />
      )}
    </Loaded>
  );
}

function MerchantsReport({ params }: { params: ReportParams }) {
  const t = useTranslations("reports");
  const query = useQuery({
    queryKey: ["admin", "reports", "merchants", params.from_date, params.to_date],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/admin/reports/merchants", {
          params: { query: { from_date: params.from_date, to_date: params.to_date } },
        }),
      ),
    placeholderData: keepPreviousData,
  });
  type Row = Schemas["MerchantPerformanceOut"];
  const columns: ReportColumn<Row>[] = [
    {
      key: "name",
      header: t("col.merchant"),
      cell: (r) => (
        <Link className="font-medium text-action hover:underline" href={`/merchants/${r.merchant_id}`}>
          {r.merchant_name}
        </Link>
      ),
    },
    { key: "paid", header: t("col.paidOrders"), numeric: true, cell: (r) => count(r.paid_orders) },
    { key: "delivered", header: t("col.delivered"), numeric: true, cell: (r) => count(r.delivered_orders) },
    { key: "rejected", header: t("col.rejected"), numeric: true, cell: (r) => count(r.rejected_orders) },
    { key: "cancelled", header: t("col.cancelled"), numeric: true, cell: (r) => count(r.cancelled_orders) },
    { key: "failed", header: t("col.failed"), numeric: true, cell: (r) => count(r.failed_orders) },
    { key: "gmv", header: t("col.gmv"), numeric: true, cell: (r) => money(r.gmv_santim) },
    { key: "commission", header: t("col.commission"), numeric: true, cell: (r) => money(r.commission_santim) },
    { key: "average", header: t("col.averageOrder"), numeric: true, cell: (r) => money(r.average_order_santim) },
  ];
  return (
    <Loaded query={query}>
      {(data) => (
        <ReportTable
          caption={t("report.merchants")}
          columns={columns}
          rows={data.rows}
          rowKey={(r) => r.merchant_id}
          emptyText={t("empty")}
        />
      )}
    </Loaded>
  );
}

function CouriersReport({ params }: { params: ReportParams }) {
  const t = useTranslations("reports");
  const query = useQuery({
    queryKey: ["admin", "reports", "couriers", params.from_date, params.to_date],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/admin/reports/couriers", {
          params: { query: { from_date: params.from_date, to_date: params.to_date } },
        }),
      ),
    placeholderData: keepPreviousData,
  });
  type Row = Schemas["CourierPerformanceOut"];
  const columns: ReportColumn<Row>[] = [
    {
      key: "name",
      header: t("col.courier"),
      cell: (r) => (
        <Link className="font-medium text-action hover:underline" href={`/couriers/${r.courier_id}`}>
          {r.courier_name}
        </Link>
      ),
    },
    { key: "offers", header: t("col.offers"), numeric: true, cell: (r) => count(r.offers) },
    { key: "accepted", header: t("col.accepted"), numeric: true, cell: (r) => count(r.offers_accepted) },
    { key: "declined", header: t("col.declined"), numeric: true, cell: (r) => count(r.offers_declined) },
    { key: "expired", header: t("col.expired"), numeric: true, cell: (r) => count(r.offers_expired) },
    { key: "delivered", header: t("col.delivered"), numeric: true, cell: (r) => count(r.delivered_orders) },
    { key: "failed", header: t("col.failed"), numeric: true, cell: (r) => count(r.failed_orders) },
    { key: "earnings", header: t("col.earnings"), numeric: true, cell: (r) => money(r.earnings_santim) },
    {
      key: "minutes",
      header: t("col.averageMinutes"),
      numeric: true,
      cell: (r) => (r.average_delivery_minutes === null ? "—" : r.average_delivery_minutes.toFixed(1)),
    },
  ];
  return (
    <Loaded query={query}>
      {(data) => (
        <ReportTable
          caption={t("report.couriers")}
          columns={columns}
          rows={data.rows}
          rowKey={(r) => r.courier_id}
          emptyText={t("empty")}
        />
      )}
    </Loaded>
  );
}

function CancellationsReport({ params }: { params: ReportParams }) {
  const t = useTranslations("reports");
  const tStatus = useTranslations("orderStatus");
  const tActor = useTranslations("actorRole");
  const query = useQuery({
    queryKey: ["admin", "reports", "cancellations", params.from_date, params.to_date],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/admin/reports/cancellations", {
          params: { query: { from_date: params.from_date, to_date: params.to_date } },
        }),
      ),
    placeholderData: keepPreviousData,
  });
  type Row = Schemas["CancellationRowOut"];
  const columns: ReportColumn<Row>[] = [
    { key: "status", header: t("col.outcome"), cell: (r) => tStatus(r.status) },
    { key: "actor", header: t("col.endedBy"), cell: (r) => tActor(r.actor_role) },
    { key: "reason", header: t("col.reason"), cell: (r) => r.reason_code ?? t("otherReason") },
    { key: "paid", header: t("col.paid"), cell: (r) => (r.paid ? t("yes") : t("no")) },
    { key: "orders", header: t("col.orders"), numeric: true, cell: (r) => count(r.orders) },
    { key: "total", header: t("col.value"), numeric: true, cell: (r) => money(r.total_santim) },
  ];
  return (
    <Loaded query={query}>
      {(data) => (
        <div className="flex flex-col gap-2">
          <p className="text-body-sm text-text-secondary">{t("endedOf", { count: data.total_orders })}</p>
          <ReportTable
            caption={t("report.cancellations")}
            columns={columns}
            rows={data.rows}
            rowKey={(r, i) => `${r.status}-${r.actor_role}-${r.reason_code ?? ""}-${String(r.paid)}-${String(i)}`}
            emptyText={t("empty")}
          />
        </div>
      )}
    </Loaded>
  );
}

function CommissionReport({ params }: { params: ReportParams }) {
  const t = useTranslations("reports");
  const query = useQuery({
    queryKey: ["admin", "reports", "commission", params.from_date, params.to_date],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/admin/reports/commission", {
          params: { query: { from_date: params.from_date, to_date: params.to_date } },
        }),
      ),
    placeholderData: keepPreviousData,
  });
  type Row = Schemas["CommissionRowOut"];
  const columns: ReportColumn<Row>[] = [
    { key: "name", header: t("col.merchant"), cell: (r) => r.merchant_name },
    { key: "orders", header: t("col.orders"), numeric: true, cell: (r) => count(r.orders) },
    { key: "gmv", header: t("col.gmv"), numeric: true, cell: (r) => money(r.gmv_santim) },
    { key: "commission", header: t("col.commission"), numeric: true, cell: (r) => money(r.commission_santim) },
    { key: "rate", header: t("col.effectiveRate"), numeric: true, cell: (r) => formatBps(r.effective_rate_bps) },
  ];
  return (
    <Loaded query={query}>
      {(data) => (
        <ReportTable
          caption={t("report.commission")}
          columns={columns}
          rows={data.rows}
          totals={data.totals}
          totalLabel={t("total")}
          rowKey={(r) => r.merchant_id}
          emptyText={t("empty")}
        />
      )}
    </Loaded>
  );
}

function SettlementReport({ params }: { params: ReportParams }) {
  const t = useTranslations("reports");
  const query = useQuery({
    queryKey: ["admin", "reports", "settlement", params.from_date, params.to_date, params.party_type],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/admin/reports/settlement", {
          params: { query: { from_date: params.from_date, to_date: params.to_date, party_type: params.party_type } },
        }),
      ),
    placeholderData: keepPreviousData,
  });
  type Row = Schemas["SettlementRowOut"];
  const columns: ReportColumn<Row>[] = [
    {
      key: "name",
      header: params.party_type === "merchant" ? t("col.merchant") : t("col.courier"),
      cell: (r) => (
        <Link className="font-medium text-action hover:underline" href={`/${r.party_type}s/${r.party_id}`}>
          {r.name}
        </Link>
      ),
    },
    { key: "opening", header: t("col.opening"), numeric: true, cell: (r) => money(r.opening_balance_santim) },
    { key: "earned", header: t("col.earned"), numeric: true, cell: (r) => money(r.earned_santim) },
    { key: "refunds", header: t("col.refunds"), numeric: true, cell: (r) => money(r.refunds_santim) },
    { key: "adjustments", header: t("col.adjustments"), numeric: true, cell: (r) => money(r.adjustments_santim) },
    { key: "payouts", header: t("col.payouts"), numeric: true, cell: (r) => money(r.payouts_santim) },
    { key: "closing", header: t("col.closing"), numeric: true, cell: (r) => money(r.closing_balance_santim) },
  ];
  return (
    <Loaded query={query}>
      {(data) => (
        <ReportTable
          caption={t("report.settlement")}
          columns={columns}
          rows={data.rows}
          rowKey={(r) => r.party_id}
          emptyText={t("empty")}
        />
      )}
    </Loaded>
  );
}
