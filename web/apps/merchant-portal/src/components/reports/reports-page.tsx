"use client";

import { Stat } from "@adamago/ui/components/card";
import { EmptyState } from "@adamago/ui/components/states";
import { Table, TableCard, TableHead, Td, Th, Tr } from "@adamago/ui/components/table";
import { Select } from "@adamago/ui/components/select";
import { unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { Pager as PagerButtons } from "@adamago/ui/components/pager";
import { cn } from "@adamago/ui/lib/cn";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { Field, FieldError } from "@adamago/ui/components/field";
import { PageHeader } from "@adamago/ui/components/page-header";
import { ListSkeleton, QueryError } from "@/components/query-state";
import { Section } from "@/components/section";
import { api } from "@/lib/api";
import { adamaToday, addDays, useFormat } from "@/lib/format";
import { useMerchant } from "@/lib/merchant";
import { monthlyTotals, type Totals } from "@/lib/reports";

import { SalesChart } from "./sales-chart";

type Period = "7" | "30" | "month" | "custom";

/**
 * The owner's reports: totals for a period (orders, sales, commission, net,
 * waiting payout), daily sales, monthly sales for a year, completed orders
 * and payouts. Days and months are Adama days; orders count on the day
 * they were delivered.
 */
export function ReportsPage() {
  const t = useTranslations("reports");
  const today = adamaToday();
  const [period, setPeriod] = useState<Period>("30");
  const [custom, setCustom] = useState({ from: addDays(today, -6), to: today });
  const range =
    period === "7"
      ? { from: addDays(today, -6), to: today }
      : period === "30"
        ? { from: addDays(today, -29), to: today }
        : period === "month"
          ? { from: `${today.slice(0, 7)}-01`, to: today }
          : custom;
  const customInvalid = period === "custom" && (custom.from > custom.to || !custom.from || !custom.to);

  return (
    <div className="flex flex-col gap-5">
      <PageHeader title={t("title")} description={t("subtitle")} />
      <div className="flex flex-wrap items-end gap-3">
        <Field id="report-period" label={t("period")} className="w-48">
            <Select id="report-period" value={period} onChange={(e) => { setPeriod(e.target.value as Period); }}>
              <option value="7">{t("periods.7")}</option>
              <option value="30">{t("periods.30")}</option>
              <option value="month">{t("periods.month")}</option>
              <option value="custom">{t("periods.custom")}</option>
            </Select>
          </Field>
        {period === "custom" ? (
          <>
            <Field id="report-from" label={t("from")}>
              <Input id="report-from" type="date" max={today} value={custom.from} onChange={(e) => { setCustom({ ...custom, from: e.target.value }); }} />
            </Field>
            <Field id="report-to" label={t("to")}>
              <Input id="report-to" type="date" max={today} value={custom.to} onChange={(e) => { setCustom({ ...custom, to: e.target.value }); }} />
            </Field>
          </>
        ) : null}
      </div>
      {customInvalid ? <FieldError>{t("rangeInvalid")}</FieldError> : <DailyReport from={range.from} to={range.to} />}
      <MonthlyReport />
      <CompletedOrders />
      <Payouts />
    </div>
  );
}

function useEarnings(from: string, to: string) {
  const { merchantId } = useMerchant();
  return useQuery({
    queryKey: ["reports", merchantId, "earnings", from, to],
    queryFn: () =>
      unwrap(api.GET("/api/v1/merchant/earnings", { params: { query: { merchant_id: merchantId, from, to } } })),
    placeholderData: keepPreviousData,
  });
}

function Tiles({ totals, pending, requested }: { totals: Totals; pending: number; requested: number }) {
  const t = useTranslations("reports");
  const format = useFormat();
  const tiles = [
    { label: t("completedOrders"), value: format.count(totals.order_count) },
    { label: t("sales"), value: format.money(totals.gross_santim) },
    { label: t("commission"), value: format.money(totals.commission_santim) },
    { label: t("net"), value: format.money(totals.net_santim) },
    { label: t("pendingPayout"), value: format.money(pending), hint: requested > 0 ? t("requested", { amount: format.money(requested) }) : null },
  ];
  return (
    <div className="grid grid-cols-2 gap-3 xl:grid-cols-5">
      {tiles.map((tile) => (
        <Stat key={tile.label} label={tile.label} value={tile.value} hint={tile.hint} />
      ))}
    </div>
  );
}

function DailyReport({ from, to }: { from: string; to: string }) {
  const t = useTranslations("reports");
  const format = useFormat();
  const query = useEarnings(from, to);
  const [showTable, setShowTable] = useState(false);
  if (query.isPending) return <ListSkeleton rows={3} />;
  if (query.isError) return <QueryError error={query.error} onRetry={() => { void query.refetch(); }} />;
  const data = query.data;
  const points = data.days.map((day) => ({
    key: day.date,
    label: format.day(day.date),
    value: day.gross_santim,
    details: [
      t("tipSales", { amount: format.money(day.gross_santim) }),
      t("tipOrders", { count: day.order_count }),
      t("tipNet", { amount: format.money(day.net_santim) }),
    ],
  }));
  return (
    <div className={cn("flex flex-col gap-5", query.isPlaceholderData && "opacity-60")}>
      <Tiles totals={data.totals} pending={data.pending_payout_santim} requested={data.requested_payout_santim} />
      <Section title={t("dailyTitle")} description={t("dailyHint")}>
        <SalesChart points={points} label={t("dailyTitle")} />
        <Button variant="link" className="self-start" aria-expanded={showTable} onClick={() => { setShowTable(!showTable); }}>
          {showTable ? t("hideTable") : t("showTable")}
        </Button>
        {showTable ? <TotalsTable rows={data.days.map((d) => ({ key: d.date, label: format.day(d.date), ...d })).reverse()} firstColumn={t("day")} /> : null}
      </Section>
    </div>
  );
}

function MonthlyReport() {
  const t = useTranslations("reports");
  const format = useFormat();
  const today = adamaToday();
  const thisYear = Number.parseInt(today.slice(0, 4), 10);
  const [year, setYear] = useState(thisYear);
  const from = `${year}-01-01`;
  const to = year === thisYear ? today : `${year}-12-31`;
  const query = useEarnings(from, to);
  const months = query.data ? monthlyTotals(query.data.days) : [];
  return (
    <Section title={t("monthlyTitle")} description={t("monthlyHint")}>
      <Field id="report-year" label={t("year")} className="w-32">
          <Select id="report-year" value={year} onChange={(e) => { setYear(Number(e.target.value)); }}>
            {[0, 1, 2].map((back) => (
              <option key={back} value={thisYear - back}>
                {thisYear - back}
              </option>
            ))}
          </Select>
        </Field>
      {query.isPending ? <ListSkeleton rows={2} /> : null}
      {query.isError ? <QueryError error={query.error} onRetry={() => { void query.refetch(); }} /> : null}
      {query.isSuccess ? (
        <div className={cn("flex flex-col gap-4", query.isPlaceholderData && "opacity-60")}>
          <SalesChart
            label={t("monthlyTitle")}
            points={months.map((m) => ({
              key: m.month,
              label: format.month(m.month),
              value: m.gross_santim,
              details: [t("tipSales", { amount: format.money(m.gross_santim) }), t("tipOrders", { count: m.order_count }), t("tipNet", { amount: format.money(m.net_santim) })],
            }))}
          />
          <TotalsTable rows={months.map((m) => ({ key: m.month, label: format.month(m.month), ...m })).reverse()} firstColumn={t("month")} />
        </div>
      ) : null}
    </Section>
  );
}

function TotalsTable({ rows, firstColumn }: { rows: (Totals & { key: string; label: string })[]; firstColumn: string }) {
  const t = useTranslations("reports");
  const format = useFormat();
  return (
    <TableCard bare className="max-h-96 overflow-y-auto">
      <Table>
        <TableHead className="sticky top-0">
          <tr>
            <Th>{firstColumn}</Th>
            <Th numeric>{t("completedOrders")}</Th>
            <Th numeric>{t("sales")}</Th>
            <Th numeric>{t("commission")}</Th>
            <Th numeric>{t("refunds")}</Th>
            <Th numeric>{t("net")}</Th>
            <Th numeric>{t("paidOut")}</Th>
          </tr>
        </TableHead>
        <tbody>
          {rows.map((row) => (
            <Tr key={row.key}>
              <Th scope="row" className="h-11 text-body-sm font-normal">{row.label}</Th>
              <Td numeric>{format.count(row.order_count)}</Td>
              <Td numeric>{format.money(row.gross_santim)}</Td>
              <Td numeric>{format.money(row.commission_santim)}</Td>
              <Td numeric>{format.money(row.refunds_santim)}</Td>
              <Td numeric className="font-medium">{format.money(row.net_santim)}</Td>
              <Td numeric>{format.money(row.payouts_santim)}</Td>
            </Tr>
          ))}
        </tbody>
      </Table>
    </TableCard>
  );
}

function Pager({ page, hasNext, onPage }: { page: number; hasNext: boolean; onPage: (page: number) => void }) {
  const t = useTranslations("reports");
  if (page === 1 && !hasNext) return null;
  return (
    <PagerButtons
      page={page}
      hasNext={hasNext}
      onPage={onPage}
      labels={{ nav: t("pages"), page: t("page", { page }), previous: t("previous"), next: t("next") }}
    />
  );
}

function CompletedOrders() {
  const t = useTranslations("reports");
  const format = useFormat();
  const { merchantId } = useMerchant();
  const [day, setDay] = useState("");
  const [page, setPage] = useState(1);
  const query = useQuery({
    queryKey: ["reports", merchantId, "completed", day, page],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/merchant/orders", {
          params: { query: { merchant_id: merchantId, status: "delivered", page, page_size: 20, ...(day ? { date: day } : {}) } },
        }),
      ),
    placeholderData: keepPreviousData,
  });
  return (
    <Section title={t("completedTitle")} description={t("completedHint")}>
      <div className="flex flex-wrap items-end gap-3">
        <Field id="completed-day" label={t("placedOn")}>
          <Input id="completed-day" type="date" max={adamaToday()} value={day} onChange={(e) => { setDay(e.target.value); setPage(1); }} />
        </Field>
        {day ? <Button size="sm" variant="ghost" onClick={() => { setDay(""); setPage(1); }}>{t("allDays")}</Button> : null}
      </div>
      {query.isPending ? <ListSkeleton rows={3} /> : null}
      {query.isError ? <QueryError error={query.error} onRetry={() => { void query.refetch(); }} /> : null}
      {query.isSuccess && query.data.items.length === 0 ? <EmptyState bare title={t("noCompleted")} /> : null}
      {query.isSuccess && query.data.items.length > 0 ? (
        <TableCard bare>
          <Table>
            <TableHead>
              <tr>
                <Th>{t("order")}</Th>
                <Th>{t("placed")}</Th>
                <Th numeric>{t("itemsCol")}</Th>
                <Th numeric>{t("sales")}</Th>
              </tr>
            </TableHead>
            <tbody>
              {query.data.items.map((order) => (
                <Tr key={order.id}>
                  <Td className="font-medium">#{order.short_code}</Td>
                  <Td>{format.dateTime(order.created_at)}</Td>
                  <Td numeric>{format.count(order.item_count)}</Td>
                  <Td numeric>{format.money(order.subtotal_santim)}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        </TableCard>
      ) : null}
      {query.data ? <Pager page={page} hasNext={query.data.has_next} onPage={setPage} /> : null}
    </Section>
  );
}

function Payouts() {
  const t = useTranslations("reports");
  const format = useFormat();
  const { merchantId } = useMerchant();
  const [page, setPage] = useState(1);
  const query = useQuery({
    queryKey: ["reports", merchantId, "payouts", page],
    queryFn: () =>
      unwrap(api.GET("/api/v1/merchant/payouts", { params: { query: { merchant_id: merchantId, page, page_size: 20 } } })),
    placeholderData: keepPreviousData,
  });
  return (
    <Section title={t("payoutsTitle")} description={t("payoutsHint")}>
      {query.isPending ? <ListSkeleton rows={3} /> : null}
      {query.isError ? <QueryError error={query.error} onRetry={() => { void query.refetch(); }} /> : null}
      {query.isSuccess && query.data.items.length === 0 ? <EmptyState bare title={t("noPayouts")} /> : null}
      {query.isSuccess && query.data.items.length > 0 ? (
        <TableCard bare>
          <Table>
            <TableHead>
              <tr>
                <Th>{t("payoutPeriod")}</Th>
                <Th numeric>{t("amount")}</Th>
                <Th>{t("payoutStatus")}</Th>
                <Th>{t("method")}</Th>
                <Th>{t("reference")}</Th>
              </tr>
            </TableHead>
            <tbody>
              {query.data.items.map((payout) => (
                <Tr key={payout.id}>
                  <Td>{t("periodRange", { from: format.day(payout.period_start), to: format.day(payout.period_end) })}</Td>
                  <Td numeric className="font-medium">{format.money(payout.amount_santim)}</Td>
                  <Td>
                    {t(`payoutStatuses.${payout.status}`)}
                    {payout.paid_at ? ` · ${format.dateTime(payout.paid_at)}` : ""}
                  </Td>
                  <Td>{payout.method ? t(`methods.${payout.method}`) : "—"}</Td>
                  <Td className="font-mono">{payout.reference ?? "—"}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        </TableCard>
      ) : null}
      {query.data ? <Pager page={page} hasNext={query.data.has_next} onPage={setPage} /> : null}
    </Section>
  );
}
