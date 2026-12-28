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
import { PayoutAccountInfo } from "./payout-account-info";

type Payout = Schemas["PayoutOut"];
type Status = Schemas["PayoutStatus"];
type Method = Schemas["PayoutMethod"];

const STATUSES: Status[] = ["requested", "paid", "cancelled"];
const METHODS: Method[] = ["bank_transfer", "telebirr"];
const REFERENCE_MAX = 128;

export function PayoutsTab() {
  const t = useTranslations("finance");
  const tStatus = useTranslations("payoutStatus");
  const tParty = useTranslations("partyType");
  const tMethod = useTranslations("payoutMethod");
  const { get, page } = useUrlState();
  const partyType = oneOf(get("party_type"), PARTY_TYPES);
  const params = compact({
    status: oneOf(get("status"), STATUSES),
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
          <span className="text-caption text-text-secondary">{tParty(p.party_type)}</span>
        </span>
      ),
    },
    { key: "payTo", header: t("payTo"), cell: (p) => <PayoutAccountInfo account={p.payout_account} /> },
    { key: "amount", header: t("amount"), numeric: true, cell: (p) => formatSantim(p.amount_santim) },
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
          {p.note ? <span className="text-caption text-text-secondary">{p.note}</span> : null}
        </span>
      ),
    },
    { key: "created", secondary: true, header: t("created"), cell: (p) => formatDateTime(p.paid_at ?? p.created_at) },
    {
      key: "actions",
      header: t("actions"), actions: true,
      cell: (p) =>
        p.status === "requested" ? (
          <Can permission="finance.payout">
            <span className="flex gap-1">
              <MarkPaidDialog payout={p} />
              <CancelPayoutDialog payout={p} />
            </span>
          </Can>
        ) : null,
    },
  ];

  return (
    <>
      <FilterBar>
        <SelectFilter name="status" label={t("status")} options={STATUSES.map((s) => ({ value: s, label: tStatus(s) }))} />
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

function MarkPaidDialog({ payout }: { payout: Payout }) {
  const t = useTranslations("finance");
  const tMethod = useTranslations("payoutMethod");
  const client = useQueryClient();
  // The method the party asked to be paid by, unless finance pays otherwise.
  const accountMethod: Method = payout.payout_account?.method ?? "bank_transfer";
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
      title={t("markPaidTitle", { amount: formatSantim(payout.amount_santim), name: payout.party_name ?? "" })}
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
        <PayoutAccountInfo account={payout.payout_account} />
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
