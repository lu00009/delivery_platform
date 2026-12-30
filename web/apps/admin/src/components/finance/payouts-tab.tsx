"use client";

import { Field } from "@adamago/ui/components/field";
import { Select } from "@adamago/ui/components/select";
import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { toast } from "@adamago/ui/components/toaster";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { ActionDialog } from "@/components/action-dialog";
import { type Column, DataTable } from "@/components/data-table";
import { EntityFilter } from "@/components/entity-picker";
import { FilterBar, SelectFilter } from "@/components/filters";
import { FormDialog } from "@/components/form-dialog";
import { StatusBadge } from "@/components/status-badge";
import { api } from "@/lib/api";
import { formatDate, formatDateTime, formatSantim } from "@/lib/format";
import { Can } from "@/lib/permissions";
import { courierName, merchantName, searchCouriers, searchMerchants } from "@/lib/pickers";
import { compact } from "@/lib/query";
import { oneOf, useUrlState } from "@/lib/url-state";

import { CreatePayoutDialog, PARTY_TYPES } from "./create-payout-dialog";
import { FundsCheck } from "./funds-check";
import { PayoutAccountInfo } from "./payout-account-info";
import { PayoutHistoryDialog } from "./payout-history-dialog";

type Payout = Schemas["PayoutOut"];
type Status = Schemas["PayoutStatus"];
type Method = Schemas["PayoutMethod"];

const STATUSES: Status[] = ["requested", "processing", "paid", "failed", "cancelled"];
const KINDS: Schemas["PayoutKind"][] = ["on_demand", "weekly", "admin"];
const METHODS: Method[] = ["bank_transfer", "telebirr"];
/** What an automatic provider, or our API about it, says; other words are shown as they are. */
const PROVIDER_STATUSES = [
  "pending",
  "blocked",
  "auth_needed",
  "otp_needed",
  "otp_failed",
  "reversed",
  "low_balance",
  "exceeds_balance",
  "not_found",
  "amount_mismatch",
] as const;
const REFERENCE_MAX = 128;
const REASON_MAX = 500;

export function PayoutsTab() {
  const t = useTranslations("finance");
  const tStatus = useTranslations("payoutStatus");
  const tParty = useTranslations("partyType");
  const tMethod = useTranslations("payoutMethod");
  const tKind = useTranslations("payoutKind");
  const { get, page, set } = useUrlState();
  const batchId = get("batch_id");
  const partyType = oneOf(get("party_type"), PARTY_TYPES);
  const params = compact({
    status: oneOf(get("status"), STATUSES),
    kind: oneOf(get("kind"), KINDS),
    batch_id: batchId,
    party_type: partyType,
    party_id: partyType ? get("party_id") : undefined,
    page,
  });
  const query = useQuery({
    queryKey: ["admin", "finance", "payouts", params],
    queryFn: () => unwrap(api.GET("/api/v1/admin/payouts", { params: { query: params } })),
    placeholderData: keepPreviousData,
  });

  const columns: Column<Payout>[] = [
    {
      key: "party",
      header: t("party"),
      cell: (p) => (
        <span className="flex flex-col">
          <span className="font-medium">{p.party_name ?? p.party_id}</span>
          <span className="text-caption text-text-secondary">
            {tParty(p.party_type)} · {tKind(p.kind)}
          </span>
        </span>
      ),
    },
    { key: "payTo", header: t("payTo"), cell: (p) => <PayTo payout={p} /> },
    {
      key: "amount",
      header: t("amount"),
      numeric: true,
      cell: (p) => (
        <span className="flex flex-col">
          <span className="font-medium">{formatSantim(p.send_santim)}</span>
          {p.fee_santim > 0 ? (
            <span className="text-caption text-text-secondary">
              {t("afterFee", { fee: formatSantim(p.fee_santim) })}
            </span>
          ) : null}
        </span>
      ),
    },
    {
      key: "period",
      header: t("period"),
      cell: (p) => `${formatDate(p.period_start)} – ${formatDate(p.period_end)}`,
    },
    {
      key: "status",
      header: t("status"),
      cell: (p) => (
        <span className="flex flex-col gap-1">
          <StatusBadge status={p.status} label={tStatus(p.status)} />
          {p.method ? (
            <span className="text-caption text-text-secondary">
              {tMethod(p.method)}
              {p.reference ? ` · ${p.reference}` : ""}
            </span>
          ) : null}
          <ProviderStatus payout={p} />
          {p.failure_reason ? <span className="text-caption text-error">{p.failure_reason}</span> : null}
          {p.note ? <span className="text-caption text-text-secondary">{p.note}</span> : null}
        </span>
      ),
    },
    { key: "created", secondary: true, header: t("created"), cell: (p) => formatDateTime(p.paid_at ?? p.created_at) },
    {
      key: "actions",
      header: t("actions"), actions: true,
      cell: (p) => (
        <span className="flex justify-end gap-1">
          {p.status === "requested" || p.status === "processing" ? (
            <Can permission="finance.payout">
              <MarkPaidDialog payout={p} />
              {p.status === "requested" ? <StartPayoutButton payout={p} /> : null}
              <FailPayoutDialog payout={p} />
              {p.status === "requested" ? <CancelPayoutDialog payout={p} /> : null}
            </Can>
          ) : null}
          <PayoutHistoryDialog payout={p} />
        </span>
      ),
    },
  ];

  return (
    <>
      <FundsCheck />
      <FilterBar>
        <SelectFilter name="status" label={t("status")} options={STATUSES.map((s) => ({ value: s, label: tStatus(s) }))} />
        <SelectFilter name="kind" label={t("kind")} options={KINDS.map((k) => ({ value: k, label: tKind(k) }))} />
        <SelectFilter
          name="party_type"
          label={t("partyType")}
          options={PARTY_TYPES.map((p) => ({ value: p, label: tParty(p) }))}
        />
        {partyType ? (
          <EntityFilter
            key={partyType}
            name="party_id"
            kind={partyType}
            label={tParty(partyType)}
            search={partyType === "merchant" ? searchMerchants : searchCouriers}
            resolve={partyType === "merchant" ? merchantName : courierName}
          />
        ) : null}
        {batchId ? (
          <Button
            variant="secondary"
            onClick={() => {
              set({ batch_id: null });
            }}
          >
            {t("allRuns")}
          </Button>
        ) : null}
        <div className="ml-auto">
          <Can permission="finance.payout">
            <CreatePayoutDialog triggerLabel={t("newPayout")} />
          </Can>
        </div>
      </FilterBar>
      <DataTable
        caption={t("tab.payouts")}
        columns={columns}
        data={query.data}
        isPending={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        rowKey={(p) => p.id}
        sort=""
        emptyText={t("noPayouts")}
      />
    </>
  );
}

/** The account this payout goes to: as it was when requested, else (older payouts) as it is now. */
function PayTo({ payout }: { payout: Payout }) {
  const tMethod = useTranslations("payoutMethod");
  if (!payout.to_method) return <PayoutAccountInfo account={payout.payout_account} />;
  return (
    <span className="flex flex-col text-body-sm">
      <span className="font-medium">
        {payout.to_method === "telebirr" ? tMethod("telebirr") : (payout.to_bank_name ?? "")} · {payout.to_account}
      </span>
      <span className="text-caption text-text-secondary">{payout.to_holder_name}</span>
    </span>
  );
}

/** Who sends an open payout when it is not finance, and what they last said. */
function ProviderStatus({ payout }: { payout: Payout }) {
  const t = useTranslations("finance");
  if (payout.provider === "manual" || (payout.status !== "requested" && payout.status !== "processing")) return null;
  const known = oneOf(payout.provider_status ?? undefined, PROVIDER_STATUSES);
  const waits = known !== undefined && known !== "pending";
  return (
    <span className={waits ? "text-caption text-warning" : "text-caption text-text-secondary"}>
      {t("byChapa")}
      {known ? ` · ${t(`payoutProviderStatus.${known}`)}` : payout.provider_status ? ` · ${payout.provider_status}` : ""}
    </span>
  );
}

/**
 * requested -> processing: tells the others that someone is sending it. Takes a
 * payout that Chapa has not sent yet over from Chapa.
 */
function StartPayoutButton({ payout }: { payout: Payout }) {
  const t = useTranslations("finance");
  const client = useQueryClient();
  const mutation = useMutation({
    mutationFn: () =>
      unwrap(api.POST("/api/v1/admin/payouts/{payout_id}/start", { params: { path: { payout_id: payout.id } } })),
    onSuccess: async () => {
      toast.success(t("payoutStarted"));
      await client.invalidateQueries({ queryKey: ["admin", "finance"] });
    },
  });
  return (
    <Button
      size="sm"
      variant="ghost"
      disabled={mutation.isPending}
      onClick={() => {
        mutation.mutate();
      }}
    >
      {t(payout.provider === "manual" ? "startPayout" : "sendByHand")}
    </Button>
  );
}

function FailPayoutDialog({ payout }: { payout: Payout }) {
  const t = useTranslations("finance");
  const client = useQueryClient();
  const mutation = useMutation({
    mutationFn: (reason: string) =>
      unwrap(
        api.POST("/api/v1/admin/payouts/{payout_id}/fail", {
          params: { path: { payout_id: payout.id } },
          body: { reason },
        }),
      ),
    onSuccess: async () => {
      toast.success(t("payoutFailed"));
      await client.invalidateQueries({ queryKey: ["admin", "finance"] });
    },
  });
  return (
    <ActionDialog
      title={t("failPayoutTitle", { amount: formatSantim(payout.amount_santim) })}
      description={t("failPayoutBody")}
      confirmLabel={t("failPayout")}
      destructive
      reason={{ label: t("reason"), maxLength: REASON_MAX }}
      pending={mutation.isPending}
      onConfirm={(reason) => mutation.mutateAsync(reason ?? "")}
      trigger={(open) => (
        <Button size="sm" variant="ghost" onClick={open}>
          {t("failPayout")}
        </Button>
      )}
    />
  );
}

function MarkPaidDialog({ payout }: { payout: Payout }) {
  const t = useTranslations("finance");
  const tMethod = useTranslations("payoutMethod");
  const client = useQueryClient();
  // The method the party asked to be paid by, unless finance pays otherwise.
  const accountMethod: Method = payout.to_method ?? payout.payout_account?.method ?? "bank_transfer";
  const [method, setMethod] = useState<Method>(accountMethod);
  const [reference, setReference] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [key, setKey] = useState("");
  const mutation = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/v1/admin/payouts/{payout_id}/mark-paid", {
          params: { path: { payout_id: payout.id }, header: { "Idempotency-Key": key } },
          body: { method, reference: reference.trim() },
        }),
      ),
    onSuccess: async () => {
      toast.success(t("payoutPaid"));
      await client.invalidateQueries({ queryKey: ["admin", "finance"] });
    },
  });
  return (
    <FormDialog
      title={t("markPaidTitle", { amount: formatSantim(payout.send_santim), name: payout.party_name ?? "" })}
      description={t("markPaidBody")}
      confirmLabel={t("markPaid")}
      pending={mutation.isPending}
      onOpen={() => {
        setMethod(accountMethod);
        setReference("");
        setError(null);
        setKey(crypto.randomUUID());
      }}
      onSubmit={() => {
        if (!reference.trim()) {
          setError(t("referenceRequired"));
          return false;
        }
        return mutation.mutateAsync();
      }}
      trigger={(open) => (
        <Button size="sm" variant="secondary" onClick={open}>
          {t("markPaid")}
        </Button>
      )}
    >
      <div className="flex flex-col gap-1 rounded-card border border-border p-3">
        <span className="text-caption text-text-secondary">{t("payTo")}</span>
        <PayTo payout={payout} />
      </div>
      <Field label={t("method")}>
        {(props) => (
          <Select
            {...props}
            value={method}
            onChange={(event) => {
              setMethod(event.target.value as Method);
            }}
          >
            {METHODS.map((value) => (
              <option key={value} value={value}>
                {tMethod(value)}
              </option>
            ))}
          </Select>
        )}
      </Field>
      <Field label={t("paymentReference")} hint={t("paymentReferenceHint")} error={error}>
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
    </FormDialog>
  );
}

function CancelPayoutDialog({ payout }: { payout: Payout }) {
  const t = useTranslations("finance");
  const client = useQueryClient();
  const mutation = useMutation({
    mutationFn: () =>
      unwrap(api.POST("/api/v1/admin/payouts/{payout_id}/cancel", { params: { path: { payout_id: payout.id } } })),
    onSuccess: async () => {
      toast.success(t("payoutCancelled"));
      await client.invalidateQueries({ queryKey: ["admin", "finance"] });
    },
  });
  return (
    <ActionDialog
      title={t("cancelPayoutTitle", { amount: formatSantim(payout.amount_santim) })}
      description={t("cancelPayoutBody")}
      confirmLabel={t("cancelPayout")}
      destructive
      pending={mutation.isPending}
      onConfirm={() => mutation.mutateAsync()}
      trigger={(open) => (
        <Button size="sm" variant="ghost" onClick={open}>
          {t("cancelPayout")}
        </Button>
      )}
    />
  );
}
