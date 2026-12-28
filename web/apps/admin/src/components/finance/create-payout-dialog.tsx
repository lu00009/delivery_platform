"use client";

import { Field } from "@adamago/ui/components/field";
import { Textarea } from "@adamago/ui/components/textarea";
import { Select } from "@adamago/ui/components/select";
import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { EntityPicker } from "@/components/entity-picker";
import { FormDialog } from "@/components/form-dialog";
import { api } from "@/lib/api";
import { addDays, formatSantim, parseEtb, santimToEtbText, todayLocal } from "@/lib/format";
import { courierName, merchantName, searchCouriers, searchMerchants } from "@/lib/pickers";

type PartyType = Schemas["PayoutPartyType"];

export const PARTY_TYPES: PartyType[] = ["merchant", "courier"];
const NOTE_MAX = 500;
const DEFAULT_PERIOD_DAYS = 7;

export interface PayoutParty {
  party_type: PartyType;
  party_id: string;
  name: string;
  available_santim: number;
}

interface Errors {
  party: string | null;
  amount: string | null;
  period: string | null;
}

/** Request a payout to a merchant or courier (paid by hand later, then marked paid). */
export function CreatePayoutDialog({ party, triggerLabel }: { party?: PayoutParty; triggerLabel: string }) {
  const t = useTranslations("finance");
  const tParty = useTranslations("partyType");
  const client = useQueryClient();
  const [partyType, setPartyType] = useState<PartyType>(party?.party_type ?? "merchant");
  const [partyId, setPartyId] = useState<string | null>(party?.party_id ?? null);
  const [amount, setAmount] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [note, setNote] = useState("");
  const [key, setKey] = useState("");
  const [errors, setErrors] = useState<Errors>({ party: null, amount: null, period: null });

  const mutation = useMutation({
    mutationFn: (body: Schemas["PayoutCreateIn"]) =>
      unwrap(api.POST("/api/v1/admin/payouts", { params: { header: { "Idempotency-Key": key } }, body })),
    onSuccess: async () => {
      toast.success(t("payoutCreated"));
      await client.invalidateQueries({ queryKey: ["admin", "finance"] });
    },
  });

  return (
    <FormDialog
      title={party ? t("createPayoutFor", { name: party.name }) : t("createPayout")}
      description={party ? t("available", { amount: formatSantim(party.available_santim) }) : t("createPayoutBody")}
      confirmLabel={t("createPayout")}
      wide
      pending={mutation.isPending}
      onOpen={() => {
        const today = todayLocal();
        setPartyType(party?.party_type ?? "merchant");
        setPartyId(party?.party_id ?? null);
        setAmount(party && party.available_santim > 0 ? santimToEtbText(party.available_santim) : "");
        setStart(addDays(today, -DEFAULT_PERIOD_DAYS));
        setEnd(today);
        setNote("");
        setErrors({ party: null, amount: null, period: null });
        setKey(crypto.randomUUID());
      }}
      onSubmit={() => {
        const santim = parseEtb(amount);
        const next: Errors = {
          party: partyId ? null : t("partyRequired"),
          amount: santim === null || santim <= 0 ? t("amountInvalid") : null,
          period: !start || !end ? t("periodRequired") : start > end ? t("periodReversed") : null,
        };
        setErrors(next);
        if (next.party || next.amount || next.period || !partyId || santim === null) return false;
        return mutation.mutateAsync({
          party_type: partyType,
          party_id: partyId,
          amount_santim: santim,
          period_start: start,
          period_end: end,
          note: note.trim() || null,
        });
      }}
      trigger={(open) => (
        <Button size={party ? "sm" : "default"} variant={party ? "secondary" : "primary"} onClick={open}>
          {triggerLabel}
        </Button>
      )}
    >
      {party ? null : (
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label={t("partyType")}>
            {(props) => (
              <Select
                {...props}
                value={partyType}
                onChange={(event) => {
                  setPartyType(event.target.value as PartyType);
                  setPartyId(null);
                }}
              >
                {PARTY_TYPES.map((value) => (
                  <option key={value} value={value}>
                    {tParty(value)}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <div className="flex flex-col gap-1">
            <EntityPicker
              key={partyType}
              label={tParty(partyType)}
              kind={partyType}
              value={partyId}
              onChange={(option) => {
                setPartyId(option?.id ?? null);
              }}
              search={partyType === "merchant" ? searchMerchants : searchCouriers}
              resolve={partyType === "merchant" ? merchantName : courierName}
            />
            {errors.party ? (
              <p role="alert" className="text-caption text-error">
                {errors.party}
              </p>
            ) : null}
          </div>
        </div>
      )}
      <Field label={t("amountEtb")} hint={t("amountHint")} error={errors.amount}>
        {(props) => (
          <Input
            {...props}
            inputMode="decimal"
            value={amount}
            onChange={(event) => {
              setAmount(event.target.value);
            }}
          />
        )}
      </Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label={t("periodStart")} error={errors.period}>
          {(props) => (
            <Input
              {...props}
              type="date"
              value={start}
              onChange={(event) => {
                setStart(event.target.value);
              }}
            />
          )}
        </Field>
        <Field label={t("periodEnd")}>
          {(props) => (
            <Input
              {...props}
              type="date"
              value={end}
              onChange={(event) => {
                setEnd(event.target.value);
              }}
            />
          )}
        </Field>
      </div>
      <Field label={t("noteOptional")}>
        {(props) => (
          <Textarea
            {...props}
            rows={2}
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
