"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";

import { type Column, DataTable } from "@/components/data-table";
import { PageHeader } from "@adamago/ui/components/page-header";
import { StatusBadge } from "@/components/status-badge";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { useUrlState } from "@/lib/url-state";

type Zone = Schemas["ZoneOut"];

export function ZonesList() {
  const t = useTranslations("zones");
  const router = useRouter();
  const { page } = useUrlState();
  const query = useQuery({
    queryKey: ["admin", "zones", "list", page],
    queryFn: () => unwrap(api.GET("/api/v1/admin/zones", { params: { query: { page } } })),
    placeholderData: keepPreviousData,
  });

  const columns: Column<Zone>[] = [
    {
      key: "name",
      header: t("name"),
      cell: (z) => (
        <Link className="font-medium hover:underline" href={`/zones/${z.id}`}>
          {z.name}
        </Link>
      ),
    },
    {
      key: "active",
      header: t("status"),
      cell: (z) => (
        <StatusBadge status={z.is_active ? "active" : "deleted"} label={z.is_active ? t("active") : t("inactive")} />
      ),
    },
    { key: "corners", header: t("corners"), cell: (z) => String(Math.max(0, (z.polygon.coordinates[0]?.length ?? 1) - 1)) },
    { key: "updated", secondary: true, header: t("updated"), cell: (z) => formatDateTime(z.updated_at) },
  ];

  return (
    <>
      <PageHeader
        title={t("title")}
        description={t("subtitle")}
        actions={
          <Button asChild>
            <Link href="/zones/new">{t("new")}</Link>
          </Button>
        }
      />
      <DataTable
        caption={t("title")}
        columns={columns}
        data={query.data}
        isPending={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        rowKey={(z) => z.id}
        sort=""
        emptyText={t("empty")}
        onRowClick={(z) => {
          router.push(`/zones/${z.id}`);
        }}
      />
    </>
  );
}
