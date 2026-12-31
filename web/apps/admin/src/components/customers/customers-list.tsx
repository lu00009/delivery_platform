"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";

import { type Column, DataTable } from "@/components/data-table";
import { FilterBar, SearchFilter, SelectFilter } from "@/components/filters";
import { PageHeader } from "@/components/page-header";
import { Initials } from "@/components/person";
import { StatusBadge } from "@/components/status-badge";
import { api } from "@/lib/api";
import { formatCount, formatDateTime } from "@/lib/format";
import { compact } from "@/lib/query";
import { oneOf, useUrlState } from "@/lib/url-state";

type Customer = Schemas["CustomerSummaryOut"];
type Status = Schemas["UserStatus"];

const STATUSES: Status[] = ["active", "suspended", "deleted"];
const SORTS = ["created_at", "-created_at", "full_name", "-full_name", "-last_login_at", "-order_count"] as const;

export function CustomersList() {
  const t = useTranslations("customers");
  const tStatus = useTranslations("userStatus");
  const router = useRouter();
  const { get, page } = useUrlState();

  const sort = oneOf(get("sort"), SORTS) ?? "-created_at";
  const params = compact({ status: oneOf(get("status"), STATUSES), q: get("q"), sort, page });
  const query = useQuery({
    queryKey: ["admin", "customers", "list", params],
    queryFn: () => unwrap(api.GET("/api/v1/admin/customers", { params: { query: params } })),
    placeholderData: keepPreviousData,
  });

  const columns: Column<Customer>[] = [
    {
      key: "name",
      header: t("name"),
      sort: "full_name",
      cell: (c) => (
        <span className="flex items-center gap-2.5">
          <Initials name={c.full_name ?? "?"} />
          <Link href={`/customers/${c.id}`} className="font-semibold hover:underline">
            {c.full_name ?? t("noName")}
          </Link>
        </span>
      ),
    },
    { key: "phone", header: t("phone"), cell: (c) => c.phone ?? "—" },
    { key: "email", header: t("email"), cell: (c) => c.email ?? "—" },
    { key: "status", header: t("status"), cell: (c) => <StatusBadge status={c.status} label={tStatus(c.status)} /> },
    { key: "orders", header: t("orders"), sort: "-order_count", cell: (c) => formatCount(c.order_count) },
    { key: "login", secondary: true, header: t("lastLogin"), sort: "-last_login_at", cell: (c) => formatDateTime(c.last_login_at) },
    { key: "created", secondary: true, header: t("joined"), sort: "created_at", cell: (c) => formatDateTime(c.created_at) },
  ];

  return (
    <>
      <PageHeader title={t("title")} description={t("subtitle")} />
      <FilterBar>
        <SearchFilter label={t("search")} placeholder={t("searchPlaceholder")} />
        <SelectFilter name="status" label={t("status")} options={STATUSES.map((s) => ({ value: s, label: tStatus(s) }))} />
      </FilterBar>
      <DataTable
        caption={t("title")}
        columns={columns}
        data={query.data}
        isPending={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        rowKey={(c) => c.id}
        sort={sort}
        emptyText={t("empty")}
        onRowClick={(c) => {
          router.push(`/customers/${c.id}`);
        }}
      />
    </>
  );
}
