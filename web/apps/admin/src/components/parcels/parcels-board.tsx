"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";

import { type Column, DataTable } from "@/components/data-table";
import { EntityFilter } from "@/components/entity-picker";
import { DateFilter, FilterBar, SearchFilter, SelectFilter } from "@/components/filters";
import { PageHeader } from "@adamago/ui/components/page-header";
import { StatusBadge } from "@/components/status-badge";
import { UrlTabs, useUrlTab } from "@/components/url-tabs";
import { api } from "@/lib/api";
import { formatDateTime, formatSantim } from "@/lib/format";
import { courierName, searchCouriers } from "@/lib/pickers";
import { compact } from "@/lib/query";
import { oneOf, useUrlState } from "@/lib/url-state";

type Parcel = Schemas["AdminParcelSummaryOut"];
type Status = Schemas["ParcelStatus"];
type Size = Schemas["ParcelSize"];
type Attention = Schemas["ParcelAttention"];

export const PARCEL_STATUSES: Status[] = [
  "pending_payment",
  "searching_courier",
  "courier_assigned",
  "courier_at_pickup",
  "picked_up",
  "on_the_way",
  "at_dropoff",
  "delivered",
  "returning",
  "returned",
  "refused_at_pickup",
  "cancelled",
  "failed",
];
export const PARCEL_SIZES: Size[] = ["envelope", "small", "medium", "large"];
const ATTENTION_KINDS: Attention[] = ["no_courier", "refused", "code_locked", "recipient_unreachable", "other"];
const TABS = ["attention", "all"] as const;
/** Parcels have no realtime events for admins: the board polls. */
export const PARCEL_REFRESH_MS = 30_000;

/** AdamaGo Send parcels: what needs an admin first, then every parcel with filters. */
export function ParcelsBoard() {
  const t = useTranslations("parcels");
  const tStatus = useTranslations("parcelStatus");
  const tSize = useTranslations("parcelSize");
  const tAttention = useTranslations("parcelAttention");
  const router = useRouter();
  const { get, page } = useUrlState();
  const tab = useUrlTab(TABS);
  const attention = tab === "attention" ? oneOf(get("attention"), ATTENTION_KINDS) : undefined;

  const params = compact({
    needs_attention: tab === "attention" ? true : undefined,
    attention,
    status: tab === "all" ? oneOf(get("status"), PARCEL_STATUSES) : undefined,
    size: oneOf(get("size"), PARCEL_SIZES),
    courier_id: get("courier_id"),
    short_code: get("short_code"),
    from_date: get("from_date"),
    to_date: get("to_date"),
    page,
  });

  const query = useQuery({
    queryKey: ["admin", "parcels", "list", params],
    queryFn: () => unwrap(api.GET("/api/v1/admin/parcels", { params: { query: params } })),
    placeholderData: keepPreviousData,
    refetchInterval: PARCEL_REFRESH_MS,
  });

  const columns: Column<Parcel>[] = [
    {
      key: "code",
      header: t("code"),
      cell: (p) => (
        <Link href={`/parcels/${p.id}`} className="font-mono font-medium hover:underline">
          {p.short_code}
        </Link>
      ),
    },
    { key: "status", header: t("status"), cell: (p) => <StatusBadge status={p.status} label={tStatus(p.status)} /> },
    ...(tab === "attention"
      ? [
          {
            key: "attention",
            header: t("attention"),
            cell: (p: Parcel) => (
              <span className="flex flex-col gap-1">
                <span className="font-medium">{tAttention(p.attention ?? "other")}</span>
                {p.needs_attention_reason ? (
                  <span className="text-caption text-text-secondary">{p.needs_attention_reason}</span>
                ) : null}
              </span>
            ),
          },
          { key: "since", header: t("since"), cell: (p: Parcel) => formatDateTime(p.needs_attention_at) },
        ]
      : []),
    { key: "size", header: t("size"), cell: (p) => tSize(p.size) },
    {
      key: "route",
      header: t("route"),
      cell: (p) => (
        <span className="flex max-w-72 flex-col">
          <span className="truncate">{p.pickup_address_text}</span>
          <span className="truncate text-caption text-text-secondary">→ {p.dropoff_address_text}</span>
        </span>
      ),
    },
    { key: "courier", header: t("courier"), cell: (p) => (p.courier_id ? t("assigned") : t("noCourier")) },
    { key: "total", header: t("total"), numeric: true, cell: (p) => formatSantim(p.total_santim) },
    { key: "created", secondary: true, header: t("created"), cell: (p) => formatDateTime(p.created_at) },
  ];

  return (
    <>
      <PageHeader title={t("title")} description={t("subtitle")} />
      <UrlTabs
        tabs={TABS}
        label={t("tabs")}
        tabLabel={(value) => t(`tab.${value}`)}
        resetParams={["attention", "status"]}
      />
      <FilterBar>
        <SearchFilter name="short_code" label={t("code")} placeholder={t("codePlaceholder")} />
        {tab === "attention" ? (
          <SelectFilter
            name="attention"
            label={t("attention")}
            options={ATTENTION_KINDS.map((kind) => ({ value: kind, label: tAttention(kind) }))}
          />
        ) : (
          <SelectFilter
            name="status"
            label={t("status")}
            options={PARCEL_STATUSES.map((s) => ({ value: s, label: tStatus(s) }))}
          />
        )}
        <SelectFilter
          name="size"
          label={t("size")}
          options={PARCEL_SIZES.map((s) => ({ value: s, label: tSize(s) }))}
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
        rowKey={(p) => p.id}
        sort=""
        emptyText={tab === "attention" ? t("emptyAttention") : t("empty")}
        onRowClick={(p) => {
          router.push(`/parcels/${p.id}`);
        }}
      />
    </>
  );
}
