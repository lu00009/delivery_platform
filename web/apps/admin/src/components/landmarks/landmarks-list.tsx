"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { PageHeader } from "@adamago/ui/components/page-header";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";

import { type Column, DataTable } from "@/components/data-table";
import { FilterBar, SearchFilter, SelectFilter } from "@/components/filters";
import { StatusBadge } from "@/components/status-badge";
import { api } from "@/lib/api";
import { compact } from "@/lib/query";
import { oneOf, useUrlState } from "@/lib/url-state";

import { LANDMARK_CATEGORIES } from "./categories";

type Landmark = Schemas["LandmarkOut"];

const STATUSES = ["active", "inactive"] as const;
const CHECKS = ["to_verify", "verified"] as const;
/** The API refuses a shorter search. */
const QUERY_MIN = 2;

export function LandmarksList() {
  const t = useTranslations("landmarks");
  const router = useRouter();
  const { get, page } = useUrlState();
  const q = get("q")?.trim();
  const status = oneOf(get("status"), STATUSES);
  const check = oneOf(get("check"), CHECKS);
  const params = compact({
    q: q && q.length >= QUERY_MIN ? q : undefined,
    category: oneOf(get("category"), LANDMARK_CATEGORIES),
    is_active: status ? status === "active" : undefined,
    needs_verification: check ? check === "to_verify" : undefined,
    page,
  });
  const query = useQuery({
    queryKey: ["admin", "landmarks", "list", params],
    queryFn: () => unwrap(api.GET("/api/v1/admin/landmarks", { params: { query: params } })),
    placeholderData: keepPreviousData,
  });

  const columns: Column<Landmark>[] = [
    {
      key: "name",
      header: t("nameEn"),
      cell: (landmark) => (
        <Link className="font-medium hover:underline" href={`/landmarks/${landmark.id}`}>
          {landmark.name_en}
        </Link>
      ),
    },
    { key: "am", secondary: true, header: t("nameAm"), cell: (landmark) => landmark.name_am ?? "—" },
    { key: "om", secondary: true, header: t("nameOm"), cell: (landmark) => landmark.name_om ?? "—" },
    { key: "category", header: t("category"), cell: (landmark) => t(`categories.${landmark.category}`) },
    {
      key: "status",
      header: t("status"),
      cell: (landmark) => (
        <span className="flex flex-wrap gap-1">
          <StatusBadge
            status={landmark.is_active ? "active" : "deleted"}
            label={landmark.is_active ? t("active") : t("inactive")}
          />
          {landmark.needs_verification ? <StatusBadge status="pending" label={t("toVerify")} /> : null}
        </span>
      ),
    },
  ];

  return (
    <>
      <PageHeader
        title={t("title")}
        description={t("subtitle")}
        actions={
          <Button asChild>
            <Link href="/landmarks/new">{t("new")}</Link>
          </Button>
        }
      />
      <FilterBar>
        <SearchFilter label={t("search")} placeholder={t("searchPlaceholder")} />
        <SelectFilter
          name="category"
          label={t("category")}
          options={LANDMARK_CATEGORIES.map((value) => ({ value, label: t(`categories.${value}`) }))}
        />
        <SelectFilter
          name="status"
          label={t("status")}
          options={STATUSES.map((value) => ({ value, label: t(value) }))}
        />
        <SelectFilter
          name="check"
          label={t("check")}
          options={[
            { value: "to_verify", label: t("toVerify") },
            { value: "verified", label: t("verified") },
          ]}
        />
      </FilterBar>
      <DataTable
        caption={t("title")}
        columns={columns}
        data={query.data}
        isPending={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        rowKey={(landmark) => landmark.id}
        sort=""
        emptyText={t("empty")}
        onRowClick={(landmark) => {
          router.push(`/landmarks/${landmark.id}`);
        }}
      />
    </>
  );
}
