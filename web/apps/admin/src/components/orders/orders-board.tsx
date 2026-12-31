"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";

import { type Column, DataTable } from "@/components/data-table";
import { EntityFilter } from "@/components/entity-picker";
import { DateFilter, FilterBar, SelectFilter } from "@/components/filters";
import { PageHeader } from "@/components/page-header";
import { StatusBadge } from "@/components/status-badge";
import { UrlTabs, useUrlTab } from "@/components/url-tabs";
import { api } from "@/lib/api";
import { formatDateTime, formatSantim } from "@/lib/format";
import { courierName, merchantName, searchCouriers, searchMerchants } from "@/lib/pickers";
import { compact } from "@/lib/query";
import { useInvalidateOn, usePollingFallback } from "@/lib/realtime";
import { oneOf, useUrlState } from "@/lib/url-state";

import { LiveIndicator } from "./live-indicator";

type Order = Schemas["AdminOrderSummaryOut"];
type Status = Schemas["OrderStatus"];

export const ORDER_STATUSES: Status[] = [
  "pending_payment",
  "payment_confirmed",
  "accepted",
  "preparing",
  "ready_for_pickup",
  "courier_assigned",
  "picked_up",
  "on_the_way",
  "delivered",
  "cancelled",
  "rejected",
  "failed",
];
const TABS = ["attention", "all"] as const;

/** The orders board: what needs an admin first, then every order with filters; updates live. */
export function OrdersBoard() {
  const t = useTranslations("orders");
  const tStatus = useTranslations("orderStatus");
  const tAttention = useTranslations("attention");
  const tIssue = useTranslations("deliveryIssue");
  const router = useRouter();
  const { get, page } = useUrlState();
  const tab = useUrlTab(TABS);

  const params = compact({
    needs_attention: tab === "attention" ? true : undefined,
    status: oneOf(get("status"), ORDER_STATUSES),
    merchant_id: get("merchant_id"),
    courier_id: get("courier_id"),
    from_date: get("from_date"),
    to_date: get("to_date"),
    page,
  });

  useInvalidateOn(["order.updated"], ["admin", "orders", "list"]);
  const query = useQuery({
    queryKey: ["admin", "orders", "list", params],
    queryFn: () => unwrap(api.GET("/api/v1/admin/orders", { params: { query: params } })),
    placeholderData: keepPreviousData,
    refetchInterval: usePollingFallback(),
  });

  const columns: Column<Order>[] = [
    {
      key: "code",
      header: t("code"),
      cell: (o) => (
        <Link href={`/orders/${o.id}`} className="font-mono font-medium hover:underline">
          {o.short_code}
        </Link>
      ),
    },
    { key: "status", header: t("status"), cell: (o) => <StatusBadge status={o.status} label={tStatus(o.status)} /> },
    ...(tab === "attention"
      ? [
          {
            key: "attention",
            header: t("attention"),
            cell: (o: Order) => (
              <span className="flex flex-col gap-1">
                <span className="font-medium">{tAttention(o.attention ?? "other")}</span>
                {o.needs_attention_reason ? (
                  <span className="text-caption text-text-secondary">
                    {tIssue.has(o.needs_attention_reason as "OTHER")
                      ? tIssue(o.needs_attention_reason as "OTHER")
                      : o.needs_attention_reason}
                  </span>
                ) : null}
              </span>
            ),
          },
          { key: "since", header: t("since"), cell: (o: Order) => formatDateTime(o.needs_attention_at) },
        ]
      : []),
    { key: "merchant", header: t("merchant"), cell: (o) => o.merchant_name },
    { key: "courier", header: t("courier"), cell: (o) => (o.courier_id ? t("assigned") : t("noCourier")) },
    { key: "total", header: t("total"), numeric: true, cell: (o) => formatSantim(o.total_santim) },
    { key: "created", secondary: true, header: t("created"), cell: (o) => formatDateTime(o.created_at) },
  ];

  return (
    <>
      <PageHeader title={t("title")} description={t("subtitle")} actions={<LiveIndicator />} />
      <UrlTabs tabs={TABS} label={t("tabs")} tabLabel={(value) => t(`tab.${value}`)} />
      <FilterBar>
        <SelectFilter
          name="status"
          label={t("status")}
          options={ORDER_STATUSES.map((s) => ({ value: s, label: tStatus(s) }))}
        />
        <EntityFilter
          name="merchant_id"
          kind="merchant"
          label={t("merchant")}
          search={searchMerchants}
          resolve={merchantName}
        />
        <EntityFilter name="courier_id" kind="courier" label={t("courier")} search={searchCouriers} resolve={courierName} />
        <DateFilter name="from_date" label={t("from")} />
        <DateFilter name="to_date" label={t("to")} />
      </FilterBar>
      <DataTable
        caption={t("title")}
        columns={columns}
        data={query.data}
        isPending={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        rowKey={(o) => o.id}
        sort=""
        emptyText={tab === "attention" ? t("emptyAttention") : t("empty")}
        onRowClick={(o) => {
          router.push(`/orders/${o.id}`);
        }}
      />
    </>
  );
}
