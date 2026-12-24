"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { StatusBadge } from "@/components/status-badge";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

import type { ReportParams } from "./reports-page";

type Export = Schemas["ExportOut"];

const POLL_MS = 3_000;
const RECENT = 5;
const LIST_KEY = ["admin", "reports", "exports"];

function exportBody(params: ReportParams): Schemas["ExportCreateIn"] {
  return {
    report: params.report,
    from_date: params.from_date,
    to_date: params.to_date,
    granularity: params.report === "sales" ? params.granularity : null,
    party_type: params.report === "settlement" ? params.party_type : null,
  };
}

/** Download the CSV through a fresh presigned link (they expire after a few minutes). */
async function download(id: string): Promise<void> {
  const fresh = await unwrap(api.GET("/api/v1/admin/reports/exports/{export_id}", { params: { path: { export_id: id } } }));
  if (fresh.download_url) window.location.assign(fresh.download_url);
}

/**
 * CSV export of the report on screen: short ranges are ready at once, longer
 * ones are built in the background and polled here until ready.
 */
export function ExportPanel({ params }: { params: ReportParams }) {
  const t = useTranslations("reports");
  const tStatus = useTranslations("exportStatus");
  const client = useQueryClient();
  const [current, setCurrent] = useState<string | null>(null);

  const create = useMutation({
    mutationFn: () => unwrap(api.POST("/api/v1/admin/reports/exports", { body: exportBody(params) })),
    onSuccess: async (created) => {
      setCurrent(created.id);
      client.setQueryData(["admin", "reports", "export", created.id], created);
      if (created.status === "ready") {
        toast.success(t("exportReady"));
        await download(created.id);
      } else {
        toast.success(t("exportQueued"));
      }
      await client.invalidateQueries({ queryKey: LIST_KEY });
    },
  });

  const tracked = useQuery({
    queryKey: ["admin", "reports", "export", current],
    queryFn: () =>
      unwrap(api.GET("/api/v1/admin/reports/exports/{export_id}", { params: { path: { export_id: current ?? "" } } })),
    enabled: current !== null,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "pending" || status === "running" ? POLL_MS : false;
    },
  });

  const recent = useQuery({
    queryKey: [...LIST_KEY, tracked.data?.status],
    queryFn: () => unwrap(api.GET("/api/v1/admin/reports/exports", { params: { query: { page_size: RECENT } } })),
  });

  const downloadMutation = useMutation({ mutationFn: download });

  function row(item: Export) {
    return (
      <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 text-body-sm">
        <span className="flex flex-col">
          <span className="font-semibold">
            {t(`report.${item.report}`)} · {item.params.from_date ?? ""} – {item.params.to_date ?? ""}
          </span>
          <span className="text-caption text-text-secondary">
            {formatDateTime(item.created_at)}
            {item.row_count === null ? "" : ` · ${t("rows", { count: item.row_count })}`}
            {item.error ? ` · ${item.error}` : ""}
          </span>
        </span>
        <span className="flex items-center gap-2">
          <StatusBadge status={item.status === "ready" ? "active" : item.status} label={tStatus(item.status)} />
          {item.status === "ready" ? (
            <Button
              size="sm"
              variant="ghost"
              disabled={downloadMutation.isPending}
              onClick={() => {
                downloadMutation.mutate(item.id);
              }}
            >
              <Download aria-hidden />
              {t("download")}
            </Button>
          ) : null}
        </span>
      </li>
    );
  }

  return (
    <details className="rounded-card border border-border bg-surface shadow-card p-4">
      <summary className="cursor-pointer text-body-sm font-semibold">{t("exports")}</summary>
      <div className="mt-3 flex flex-col gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <Button
            size="sm"
            disabled={create.isPending}
            onClick={() => {
              create.mutate();
            }}
          >
            <Download aria-hidden />
            {t("exportCsv")}
          </Button>
          <span className="text-caption text-text-secondary">{t("exportHint")}</span>
        </div>
        {recent.isPending ? (
          <p className="text-body-sm text-text-secondary">{t("loading")}</p>
        ) : recent.isError ? (
          <p role="alert" className="text-body-sm text-error">
            {t("exportsError")}{" "}
            <button type="button" className="underline" onClick={() => void recent.refetch()}>
              {t("retry")}
            </button>
          </p>
        ) : recent.data.items.length === 0 ? (
          <p className="text-body-sm text-text-secondary">{t("noExports")}</p>
        ) : (
          <ul className="flex flex-col gap-2">{recent.data.items.map(row)}</ul>
        )}
      </div>
    </details>
  );
}
