"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useTranslations } from "next-intl";

import { type Column, DataTable } from "@/components/data-table";
import { api } from "@/lib/api";
import { formatCount, formatDate, formatDateTime, formatSantim } from "@/lib/format";
import { compact } from "@/lib/query";
import { useUrlState } from "@/lib/url-state";

type Batch = Schemas["PayoutBatchOut"];

/** The automatic Monday payouts, one row per run. */
export function BatchesTab() {
  const t = useTranslations("finance");
  const { page } = useUrlState();
  const params = compact({ page });
  const query = useQuery({
    queryKey: ["admin", "finance", "batches", params],
    queryFn: () => unwrap(api.GET("/api/v1/admin/payouts/batches", { params: { query: params } })),
    placeholderData: keepPreviousData,
  });
  const columns: Column<Batch>[] = [
    {
      key: "run",
      header: t("weekOf"),
      cell: (b) => (
        <Link className="font-medium hover:underline" href={`/finance?tab=payouts&batch_id=${b.id}`}>
          {formatDate(b.run_date)}
        </Link>
      ),
    },
    { key: "count", header: t("payoutCount"), numeric: true, cell: (b) => formatCount(b.payout_count) },
    { key: "total", header: t("total"), numeric: true, cell: (b) => formatSantim(b.total_santim) },
    { key: "open", header: t("stillOpen"), numeric: true, cell: (b) => formatCount(b.open_count) },
    { key: "failed", header: t("failedCount"), numeric: true, cell: (b) => formatCount(b.failed_count) },
    {
      key: "finished",
      header: t("finished"),
      secondary: true,
      cell: (b) => (b.finished_at ? formatDateTime(b.finished_at) : t("notFinished")),
    },
  ];
  return (
    <DataTable
      caption={t("tab.batches")}
      columns={columns}
      data={query.data}
      isPending={query.isPending}
      error={query.error}
      onRetry={() => void query.refetch()}
      rowKey={(b) => b.id}
      sort=""
      emptyText={t("noBatches")}
    />
  );
}
