"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";

import { type Column, DataTable } from "@/components/data-table";
import { DateFilter, FilterBar, SearchFilter, SelectFilter } from "@/components/filters";
import { StatusBadge } from "@/components/status-badge";
import { api } from "@/lib/api";
import { formatDateTime, formatSantim } from "@/lib/format";
import { compact } from "@/lib/query";
import { oneOf, useUrlState } from "@/lib/url-state";

type Payment = Schemas["AdminPaymentOut"];
type Status = Schemas["PaymentStatus"];
type Provider = Schemas["PaymentProviderName"];

const STATUSES: Status[] = ["initiated", "pending", "succeeded", "failed", "cancelled", "refunded", "partially_refunded"];
const PROVIDERS: Provider[] = ["chapa", "telebirr", "fake"];

export function PaymentsTab() {
  const t = useTranslations("finance");
  const tStatus = useTranslations("paymentStatus");
  const { get, page } = useUrlState();
  const params = compact({
    status: oneOf(get("status"), STATUSES),
    provider: oneOf(get("provider"), PROVIDERS),
    q: get("q"),
    from_date: get("from_date"),
    to_date: get("to_date"),
    page,
  });
  const query = useQuery({
    queryKey: ["admin", "finance", "payments", params],
    queryFn: () => unwrap(api.GET("/api/v1/admin/payments", { params: { query: params } })),
    placeholderData: keepPreviousData,
  });

  const columns: Column<Payment>[] = [
    {
      key: "ref",
      header: t("txRef"),
      cell: (p) => (
        <span className="flex flex-col">
          <span className="font-mono text-caption">{p.tx_ref}</span>
          {p.provider_reference ? (
            <span className="font-mono text-caption text-text-secondary">{p.provider_reference}</span>
          ) : null}
        </span>
      ),
    },
    { key: "orders", header: t("orders"), cell: (p) => p.order_short_codes.join(", ") || "—" },
    { key: "customer", header: t("customer"), cell: (p) => p.customer_name ?? "—" },
    { key: "provider", header: t("provider"), cell: (p) => p.provider },
    {
      key: "status",
      header: t("status"),
      cell: (p) => (
        <span className="flex flex-col gap-1">
          <StatusBadge status={p.status} label={tStatus(p.status)} />
          {p.amount_mismatch ? <span className="text-caption text-error">{t("amountMismatch")}</span> : null}
          {p.failure_reason ? <span className="text-caption text-text-secondary">{p.failure_reason}</span> : null}
        </span>
      ),
    },
    { key: "amount", header: t("amount"), className: "text-right", cell: (p) => formatSantim(p.amount_santim) },
    {
      key: "refunded",
      header: t("refunded"),
      className: "text-right",
      cell: (p) => (p.refunded_santim > 0 ? formatSantim(p.refunded_santim) : "—"),
    },
    { key: "created", header: t("created"), cell: (p) => formatDateTime(p.paid_at ?? p.created_at) },
  ];

  return (
    <>
      <FilterBar>
        <SearchFilter label={t("paymentSearch")} placeholder={t("paymentSearchPlaceholder")} />
        <SelectFilter name="status" label={t("status")} options={STATUSES.map((s) => ({ value: s, label: tStatus(s) }))} />
        <SelectFilter name="provider" label={t("provider")} options={PROVIDERS.map((p) => ({ value: p, label: p }))} />
        <DateFilter name="from_date" label={t("from")} />
        <DateFilter name="to_date" label={t("to")} />
      </FilterBar>
      <DataTable
        caption={t("tab.payments")}
        columns={columns}
        data={query.data}
        isPending={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        rowKey={(p) => p.id}
        sort=""
        emptyText={t("noPayments")}
      />
    </>
  );
}
