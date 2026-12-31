"use client";

import { Field } from "@adamago/ui/components/field";
import { Textarea } from "@adamago/ui/components/textarea";
import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { toast } from "@adamago/ui/components/toaster";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { type Column, DataTable } from "@/components/data-table";
import { FilterBar, SelectFilter } from "@/components/filters";
import { FormDialog } from "@/components/form-dialog";
import { StatusBadge } from "@/components/status-badge";
import { api } from "@/lib/api";
import { formatDateTime, formatSantim } from "@/lib/format";
import { Can } from "@/lib/permissions";
import { compact } from "@/lib/query";
import { useUrlState } from "@/lib/url-state";

type Refund = Schemas["RefundOut"];
type Status = Schemas["RefundStatus"];

const STATUSES: Status[] = ["manual_required", "requested", "failed", "processed"];
const ALL = "all";
const REFERENCE_MAX = 128;
const NOTE_MAX = 500;

/** An admin sends these by hand; a failed one is still owed to the customer. */
const BY_HAND: readonly Status[] = ["manual_required", "failed"];

/** The refunds queue: `manual_required` first (money to send by hand), then any status. */
export function RefundsTab() {
  const t = useTranslations("finance");
  const tStatus = useTranslations("refundStatus");
  const { get, page } = useUrlState();
  const raw = get("status");
  const status = raw === ALL ? undefined : (STATUSES.find((s) => s === raw) ?? "manual_required");
  const params = compact({ status, page });
  const query = useQuery({
    queryKey: ["admin", "finance", "refunds", params],
    queryFn: () => unwrap(api.GET("/api/v1/admin/refunds", { params: { query: params } })),
    placeholderData: keepPreviousData,
  });

  const columns: Column<Refund>[] = [
    { key: "created", secondary: true, header: t("created"), cell: (r) => formatDateTime(r.created_at) },
    {
      key: "order",
      header: t("order"),
      cell: (r) =>
        r.order_id ? (
          <Link className="font-medium text-action hover:underline" href={`/orders/${r.order_id}`}>
            {t("viewOrder")}
          </Link>
        ) : (
          "—"
        ),
    },
    { key: "reason", header: t("reason"), cell: (r) => r.reason },
    { key: "amount", header: t("amount"), numeric: true, cell: (r) => formatSantim(r.amount_santim) },
    {
      key: "status",
      header: t("status"),
      cell: (r) => (
        <span className="flex flex-col gap-1">
          <StatusBadge status={r.status} label={tStatus(r.status)} />
          {r.provider_status ? (
            <span className="text-caption text-text-secondary">{t("providerStatus", { status: r.provider_status })}</span>
          ) : null}
          {r.failure_reason ? <span className="text-caption text-text-secondary">{r.failure_reason}</span> : null}
          {r.provider_reference ? <span className="font-mono text-caption">{r.provider_reference}</span> : null}
        </span>
      ),
    },
    {
      key: "actions",
      header: t("actions"), actions: true,
      cell: (r) =>
        BY_HAND.includes(r.status) ? (
          <Can permission="finance.payout">
            <MarkRefundedDialog refund={r} />
          </Can>
        ) : (
          formatDateTime(r.processed_at)
        ),
    },
  ];

  return (
    <>
      <FilterBar>
        <SelectFilter
          name="status"
          label={t("status")}
          allLabel={tStatus("manual_required")}
          options={[
            { value: ALL, label: t("allStatuses") },
            ...STATUSES.filter((s) => s !== "manual_required").map((s) => ({ value: s, label: tStatus(s) })),
          ]}
        />
      </FilterBar>
      <DataTable
        caption={t("tab.refunds")}
        columns={columns}
        data={query.data}
        isPending={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        rowKey={(r) => r.id}
        sort=""
        emptyText={status === "manual_required" ? t("noManualRefunds") : t("noRefunds")}
      />
    </>
  );
}

function MarkRefundedDialog({ refund }: { refund: Refund }) {
  const t = useTranslations("finance");
  const client = useQueryClient();
  const [reference, setReference] = useState("");
  const [note, setNote] = useState("");
  const [key, setKey] = useState("");
  const [errors, setErrors] = useState<{ reference: string | null; note: string | null }>({ reference: null, note: null });
  const mutation = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/v1/admin/refunds/{refund_id}/mark-refunded", {
          params: { path: { refund_id: refund.id }, header: { "Idempotency-Key": key } },
          body: { provider_reference: reference.trim(), note: note.trim() },
        }),
      ),
    onSuccess: async () => {
      toast.success(t("refundMarked"));
      await client.invalidateQueries({ queryKey: ["admin", "finance"] });
      await client.invalidateQueries({ queryKey: ["admin", "orders"] });
    },
  });

  return (
    <FormDialog
      title={t("markRefundedTitle", { amount: formatSantim(refund.amount_santim) })}
      description={t("markRefundedBody")}
      confirmLabel={t("markRefunded")}
      pending={mutation.isPending}
      onOpen={() => {
        setReference("");
        setNote("");
        setErrors({ reference: null, note: null });
        // One key per dialog: a retried submit after a lost response is not applied twice.
        setKey(crypto.randomUUID());
      }}
      onSubmit={() => {
        const next = {
          reference: reference.trim() ? null : t("referenceRequired"),
          note: note.trim() ? null : t("noteRequired"),
        };
        setErrors(next);
        if (next.reference || next.note) return false;
        return mutation.mutateAsync();
      }}
      trigger={(open) => (
        <Button size="sm" onClick={open}>
          {t("markRefunded")}
        </Button>
      )}
    >
      <Field label={t("providerReference")} hint={t("providerReferenceHint")} error={errors.reference}>
        {(props) => (
          <Input
            {...props}
            maxLength={REFERENCE_MAX}
            value={reference}
            onChange={(event) => {
              setReference(event.target.value);
            }}
          />
        )}
      </Field>
      <Field label={t("note")} hint={t("refundNoteHint")} error={errors.note}>
        {(props) => (
          <Textarea
            {...props}
            rows={3}
            maxLength={NOTE_MAX}
            value={note}
            onChange={(event) => {
              setNote(event.target.value);
            }}
          />
        )}
      </Field>
    </FormDialog>
  );
}
