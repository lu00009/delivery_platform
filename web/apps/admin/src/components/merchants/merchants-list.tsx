"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";

import { type Column, DataTable } from "@/components/data-table";
import { FilterBar, SearchFilter, SelectFilter } from "@/components/filters";
import { PageHeader } from "@adamago/ui/components/page-header";
import { StatusBadge } from "@/components/status-badge";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { compact } from "@/lib/query";
import { oneOf, useUrlState } from "@/lib/url-state";

type Merchant = Schemas["MerchantSummaryOut"];
type Status = Schemas["MerchantStatus"];
type Category = Schemas["MerchantCategory"];

const STATUSES: Status[] = ["submitted", "approved", "rejected", "suspended", "draft"];
const CATEGORIES: Category[] = ["food", "grocery_shop", "pharmacy"];
const SORTS = ["updated_at", "-updated_at", "created_at", "-created_at", "name", "-name"] as const;
/** No status in the URL: the review queue. `all`: every status. */
const ALL = "all";

export function MerchantsList() {
  const t = useTranslations("merchants");
  const tStatus = useTranslations("merchantStatus");
  const tCategory = useTranslations("merchantCategory");
  const router = useRouter();
  const { get, page } = useUrlState();

  const statusParam = get("status");
  const status = statusParam === ALL ? undefined : (oneOf(statusParam, STATUSES) ?? "submitted");
  const sort = oneOf(get("sort"), SORTS) ?? "updated_at";
  const params = compact({
    status,
    category: oneOf(get("category"), CATEGORIES),
    q: get("q"),
    sort,
    page,
  });

  const query = useQuery({
    queryKey: ["admin", "merchants", "list", params],
    queryFn: () => unwrap(api.GET("/api/v1/admin/merchants", { params: { query: params } })),
    placeholderData: keepPreviousData,
  });

  const columns: Column<Merchant>[] = [
    {
      key: "name",
      header: t("name"),
      sort: "name",
      cell: (m) => (
        <Link href={`/merchants/${m.id}`} className="font-medium hover:underline">
          {m.name}
        </Link>
      ),
    },
    { key: "category", header: t("category"), cell: (m) => tCategory(m.category) },
    { key: "phone", header: t("phone"), cell: (m) => m.phone ?? "—" },
    { key: "status", header: t("status"), cell: (m) => <StatusBadge status={m.status} label={tStatus(m.status)} /> },
    { key: "updated", secondary: true, header: t("updated"), sort: "updated_at", cell: (m) => formatDateTime(m.updated_at) },
    { key: "created", secondary: true, header: t("created"), sort: "created_at", cell: (m) => formatDateTime(m.created_at) },
  ];

  return (
    <>
      <PageHeader title={t("title")} description={t("subtitle")} />
      <FilterBar>
        <SearchFilter label={t("search")} placeholder={t("searchPlaceholder")} />
        <SelectFilter
          name="status"
          label={t("status")}
          allLabel={t("queue")}
          options={[
            { value: ALL, label: t("allStatuses") },
            ...STATUSES.filter((s) => s !== "submitted").map((s) => ({ value: s, label: tStatus(s) })),
          ]}
        />
        <SelectFilter
          name="category"
          label={t("category")}
          options={CATEGORIES.map((c) => ({ value: c, label: tCategory(c) }))}
        />
      </FilterBar>
      <DataTable
        caption={t("title")}
        columns={columns}
        data={query.data}
        isPending={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        rowKey={(m) => m.id}
        sort={sort}
        emptyText={status === "submitted" ? t("emptyQueue") : t("empty")}
        onRowClick={(m) => {
          router.push(`/merchants/${m.id}`);
        }}
      />
    </>
  );
}
