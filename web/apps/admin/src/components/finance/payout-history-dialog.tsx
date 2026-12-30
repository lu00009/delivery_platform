"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Dialog } from "@adamago/ui/components/dialog";
import { Skeleton } from "@adamago/ui/components/skeleton";
import { useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { QueryError } from "@/components/query-state";
import { StatusBadge } from "@/components/status-badge";
import { api } from "@/lib/api";
import { formatDateTime, formatSantim } from "@/lib/format";

/** Who changed the payout's status, when and why. */
export function PayoutHistoryDialog({ payout }: { payout: Schemas["PayoutOut"] }) {
  const t = useTranslations("finance");
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button
        size="sm"
        variant="ghost"
        onClick={() => {
          setOpen(true);
        }}
      >
        {t("history")}
      </Button>
      <Dialog
        open={open}
        closeOnBackdrop
        onClose={() => {
          setOpen(false);
        }}
        title={t("historyTitle", { amount: formatSantim(payout.amount_santim), name: payout.party_name ?? "" })}
      >
        <History payoutId={payout.id} />
      </Dialog>
    </>
  );
}

function History({ payoutId }: { payoutId: string }) {
  const t = useTranslations("finance");
  const tStatus = useTranslations("payoutStatus");
  const query = useQuery({
    queryKey: ["admin", "finance", "payout", payoutId],
    queryFn: () =>
      unwrap(api.GET("/api/v1/admin/payouts/{payout_id}", { params: { path: { payout_id: payoutId } } })),
  });
  if (query.isPending) return <Skeleton className="h-24" />;
  if (query.isError) return <QueryError error={query.error} onRetry={() => void query.refetch()} />;
  const history = query.data.history ?? [];
  if (history.length === 0) return <p className="text-text-secondary">{t("noHistory")}</p>;
  return (
    <ol className="flex flex-col gap-3">
      {history.map((entry) => (
        <li key={`${entry.at}-${entry.to_status}`} className="flex flex-col gap-1">
          <StatusBadge status={entry.to_status} label={tStatus(entry.to_status)} />
          <span className="text-caption text-text-secondary">
            {formatDateTime(entry.at)} · {entry.by ?? t("system")}
          </span>
          {entry.note ? <span>{entry.note}</span> : null}
        </li>
      ))}
    </ol>
  );
}
