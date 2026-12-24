"use client";

import { ApiError, type Schemas, unwrap } from "@adamago/api-client";
import { Input } from "@adamago/ui/components/input";
import { Skeleton } from "@adamago/ui/components/skeleton";
import { cn } from "@adamago/ui/lib/cn";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { type ReactNode, type SubmitEvent, useId, useState } from "react";

import { Field } from "@/components/field";
import { api } from "@/lib/api";
import { useErrorToast } from "@/lib/errors";

export type PayoutAccount = Schemas["PayoutAccountOut"];
type Method = Schemas["PayoutMethod"];

/** Same rules as the API (payouts/schemas.py, core/phone.py). */
const ACCOUNT_NUMBER = /^[0-9]{6,30}$/;
const ETHIOPIAN_MOBILE = /^(\+?251|0)[79]\d{8}$/;

export function payoutAccountKey(merchantId: string) {
  return ["merchant", merchantId, "payout-account"];
}

/** The store's payout account; null until the owner enters one (404 PAYOUT_ACCOUNT_NOT_FOUND). */
export function usePayoutAccount(merchantId: string) {
  return useQuery({
    queryKey: payoutAccountKey(merchantId),
    queryFn: async (): Promise<PayoutAccount | null> => {
      try {
        return await unwrap(
          api.GET("/api/v1/merchants/{merchant_id}/payout-account", {
            params: { path: { merchant_id: merchantId } },
          }),
        );
      } catch (error) {
        if (error instanceof ApiError && error.code === "PAYOUT_ACCOUNT_NOT_FOUND") return null;
        throw error;
      }
    },
  });
}

/** "Telebirr · +2519…" or "Bank · number". */
export function usePayoutAccountSummary() {
  const t = useTranslations("payoutAccount");
  return (account: PayoutAccount) =>
    account.method === "telebirr"
      ? `${t("telebirr")} · ${account.telebirr_phone ?? ""}`
      : `${account.bank_name ?? ""} · ${account.account_number ?? ""}`;
}

interface Errors {
  holder?: string;
  bank?: string;
  number?: string;
  phone?: string;
}

/**
 * Where AdamaGo finance sends the store's payouts: a bank account or a
 * Telebirr wallet (PUT /merchants/{id}/payout-account). Loads the current one,
 * if any; `actions` renders the form's buttons.
 */
export function PayoutAccountForm({
  merchantId,
  defaultHolder,
  onSaved,
  actions,
}: {
  merchantId: string;
  defaultHolder: string;
  onSaved: () => void;
  actions: (pending: boolean) => ReactNode;
}) {
  const query = usePayoutAccount(merchantId);
  if (query.isPending) {
    return (
      <div role="status" className="flex flex-col gap-3">
        <Skeleton className="h-10" />
        <Skeleton className="h-10" />
        <Skeleton className="h-10" />
      </div>
    );
  }
  if (query.isError) {
    return <LoadError onRetry={() => void query.refetch()} />;
  }
  return (
    <Form
      key={query.data?.updated_at ?? "new"}
      merchantId={merchantId}
      initial={query.data}
      defaultHolder={defaultHolder}
      onSaved={onSaved}
      actions={actions}
    />
  );
}

function LoadError({ onRetry }: { onRetry: () => void }) {
  const t = useTranslations("payoutAccount");
  return (
    <p role="alert" className="text-body-sm text-error">
      {t("loadError")}{" "}
      <button type="button" className="underline" onClick={onRetry}>
        {t("retry")}
      </button>
    </p>
  );
}

function Form({
  merchantId,
  initial,
  defaultHolder,
  onSaved,
  actions,
}: {
  merchantId: string;
  initial: PayoutAccount | null;
  defaultHolder: string;
  onSaved: () => void;
  actions: (pending: boolean) => ReactNode;
}) {
  const t = useTranslations("payoutAccount");
  const id = useId();
  const client = useQueryClient();
  const showError = useErrorToast();
  const [method, setMethod] = useState<Method>(initial?.method ?? "bank_transfer");
  const [holder, setHolder] = useState(initial?.account_holder_name ?? defaultHolder);
  const [bank, setBank] = useState(initial?.bank_name ?? "");
  const [number, setNumber] = useState(initial?.account_number ?? "");
  const [phone, setPhone] = useState(initial?.telebirr_phone ? `0${initial.telebirr_phone.slice(4)}` : "");
  const [errors, setErrors] = useState<Errors>({});

  const save = useMutation({
    mutationFn: (body: Schemas["PayoutAccountIn"]) =>
      unwrap(
        api.PUT("/api/v1/merchants/{merchant_id}/payout-account", {
          params: { path: { merchant_id: merchantId } },
          body,
        }),
      ),
    meta: { silent: true },
    onError: showError,
    onSuccess: (saved) => {
      client.setQueryData(payoutAccountKey(merchantId), saved);
      onSaved();
    },
  });

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    // People group account digits with spaces or dashes; the API wants digits only.
    const digits = number.replace(/[\s-]/g, "");
    const mobile = phone.trim().replace(/\s/g, "");
    const found: Errors = {};
    if (holder.trim().length < 2) found.holder = t("holderInvalid");
    if (method === "bank_transfer") {
      if (bank.trim().length < 2) found.bank = t("bankInvalid");
      if (!ACCOUNT_NUMBER.test(digits)) found.number = t("numberInvalid");
    } else if (!ETHIOPIAN_MOBILE.test(mobile)) {
      found.phone = t("phoneInvalid");
    }
    setErrors(found);
    if (Object.keys(found).length > 0) return;
    save.mutate(
      method === "bank_transfer"
        ? { method, account_holder_name: holder.trim(), bank_name: bank.trim(), account_number: digits }
        : { method, account_holder_name: holder.trim(), telebirr_phone: mobile },
    );
  }

  const methods: { value: Method; label: string }[] = [
    { value: "bank_transfer", label: t("bank") },
    { value: "telebirr", label: t("telebirr") },
  ];

  return (
    <form noValidate onSubmit={submit} className="flex flex-col gap-4">
      <p className="text-body-sm text-text-secondary">{t("hint")}</p>
      <fieldset className="flex flex-col gap-2">
        <legend className="text-body-sm font-semibold">{t("method")}</legend>
        <div className="flex flex-wrap gap-2">
          {methods.map((option) => (
            <label
              key={option.value}
              className={cn(
                "flex cursor-pointer items-center gap-2 rounded-full border px-4 py-2 text-body-sm",
                method === option.value ? "border-action bg-primary-soft text-on-primary-soft font-semibold" : "border-border",
              )}
            >
              <input
                type="radio"
                name={`${id}-method`}
                className="size-4"
                checked={method === option.value}
                onChange={() => {
                  setMethod(option.value);
                }}
              />
              {option.label}
            </label>
          ))}
        </div>
      </fieldset>
      <Field id={`${id}-holder`} label={t("holder")} hint={t("holderHint")} error={errors.holder}>
        <Input
          id={`${id}-holder`}
          maxLength={200}
          autoComplete="name"
          value={holder}
          aria-invalid={errors.holder ? true : undefined}
          onChange={(event) => {
            setHolder(event.target.value);
          }}
        />
      </Field>
      {method === "bank_transfer" ? (
        <>
          <Field id={`${id}-bank`} label={t("bankName")} error={errors.bank}>
            <Input
              id={`${id}-bank`}
              maxLength={100}
              placeholder={t("bankNameHint")}
              value={bank}
              aria-invalid={errors.bank ? true : undefined}
              onChange={(event) => {
                setBank(event.target.value);
              }}
            />
          </Field>
          <Field id={`${id}-number`} label={t("number")} error={errors.number}>
            <Input
              id={`${id}-number`}
              inputMode="numeric"
              autoComplete="off"
              maxLength={40}
              value={number}
              aria-invalid={errors.number ? true : undefined}
              onChange={(event) => {
                setNumber(event.target.value);
              }}
            />
          </Field>
        </>
      ) : (
        <Field id={`${id}-phone`} label={t("phone")} error={errors.phone}>
          <Input
            id={`${id}-phone`}
            type="tel"
            inputMode="tel"
            placeholder="0911223344"
            value={phone}
            aria-invalid={errors.phone ? true : undefined}
            onChange={(event) => {
              setPhone(event.target.value);
            }}
          />
        </Field>
      )}
      {actions(save.isPending)}
    </form>
  );
}
