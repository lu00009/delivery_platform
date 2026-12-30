"use client";

import { choiceVariants } from "@adamago/ui/components/choice";
import { ApiError, type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Dialog, DialogFooter } from "@adamago/ui/components/dialog";
import { Input } from "@adamago/ui/components/input";
import { Notice } from "@adamago/ui/components/notice";
import { Select } from "@adamago/ui/components/select";
import { Skeleton } from "@adamago/ui/components/skeleton";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { type ReactNode, type SubmitEvent, useId, useState } from "react";

import { Field } from "@adamago/ui/components/field";
import { api } from "@/lib/api";
import { useErrorToast } from "@/lib/errors";
import { useFormat } from "@/lib/format";

export type PayoutAccount = Schemas["PayoutAccountOut"];
type Method = Schemas["PayoutMethod"];
type Options = Schemas["PayoutOptionsOut"];

/** Same rules as the API (payouts/schemas.py, core/phone.py). */
const OTP_CODE = /^\d{6}$/;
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

/** What an account may be: Telebirr or not, and the banks to choose from (null: any). */
function usePayoutOptions() {
  return useQuery({
    queryKey: ["payout-options"],
    queryFn: () => unwrap(api.GET("/api/v1/payout-options")),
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
 * if any; `actions` renders the form's buttons. Once the store is approved the
 * API asks for a code sent to the owner's phone: the form then asks for it.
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
  const options = usePayoutOptions();
  if (query.isPending || options.isPending) {
    return (
      <div role="status" className="flex flex-col gap-3">
        <Skeleton className="h-10" />
        <Skeleton className="h-10" />
        <Skeleton className="h-10" />
      </div>
    );
  }
  if (query.isError || options.isError) {
    return (
      <LoadError
        onRetry={() => {
          if (query.isError) void query.refetch();
          if (options.isError) void options.refetch();
        }}
      />
    );
  }
  return (
    <Form
      key={query.data?.updated_at ?? "new"}
      merchantId={merchantId}
      initial={query.data}
      options={options.data}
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
  options,
  defaultHolder,
  onSaved,
  actions,
}: {
  merchantId: string;
  initial: PayoutAccount | null;
  options: Options;
  defaultHolder: string;
  onSaved: () => void;
  actions: (pending: boolean) => ReactNode;
}) {
  const t = useTranslations("payoutAccount");
  const id = useId();
  const client = useQueryClient();
  const showError = useErrorToast();
  const [method, setMethod] = useState<Method>(
    options.telebirr ? (initial?.method ?? "bank_transfer") : "bank_transfer",
  );
  const [holder, setHolder] = useState(initial?.account_holder_name ?? defaultHolder);
  const { banks } = options;
  // A bank typed before there was a list must be chosen from it now.
  const [bank, setBank] = useState(() => {
    const saved = initial?.bank_name ?? "";
    return banks === null || banks.includes(saved) ? saved : "";
  });
  const [number, setNumber] = useState(initial?.account_number ?? "");
  const [phone, setPhone] = useState(initial?.telebirr_phone ? `0${initial.telebirr_phone.slice(4)}` : "");
  const [errors, setErrors] = useState<Errors>({});
  /** The change waiting for the code sent by SMS. */
  const [waiting, setWaiting] = useState<Schemas["PayoutAccountChangeIn"] | null>(null);

  const sendCode = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/v1/merchants/{merchant_id}/payout-account/otp", {
          params: { path: { merchant_id: merchantId } },
        }),
      ),
    meta: { silent: true },
    onError: showError,
  });

  const save = useMutation({
    mutationFn: (body: Schemas["PayoutAccountChangeIn"]) =>
      unwrap(
        api.PUT("/api/v1/merchants/{merchant_id}/payout-account", {
          params: { path: { merchant_id: merchantId } },
          body,
        }),
      ),
    meta: { silent: true },
    onError: (error, body) => {
      if (error instanceof ApiError && error.code === "PAYOUT_OTP_REQUIRED") {
        sendCode.mutate(undefined, {
          onSuccess: () => {
            setWaiting(body);
          },
        });
        return;
      }
      showError(error);
    },
    onSuccess: (saved) => {
      setWaiting(null);
      client.setQueryData(payoutAccountKey(merchantId), saved);
      void client.invalidateQueries({ queryKey: ["earnings", merchantId] });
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
      if (bank.trim().length < 2) found.bank = t(banks === null ? "bankInvalid" : "bankChoose");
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
    ...(options.telebirr ? [{ value: "telebirr" as const, label: t("telebirr") }] : []),
  ];

  const pending = save.isPending || sendCode.isPending;
  return (
    <>
    <form noValidate onSubmit={submit} className="flex flex-col gap-4">
      <p className="text-body-sm text-text-secondary">{t("hint")}</p>
      {initial ? <AccountNotices account={initial} /> : null}
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1.5 text-label">{t("method")}</legend>
        <div className="flex flex-wrap gap-2">
          {methods.map((option) => (
            <label
              key={option.value}
              className={choiceVariants({ selected: method === option.value })}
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
            {banks === null ? (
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
            ) : (
              <Select
                id={`${id}-bank`}
                value={bank}
                aria-invalid={errors.bank ? true : undefined}
                onChange={(event) => {
                  setBank(event.target.value);
                }}
              >
                <option value="" disabled>
                  {t("bankChoose")}
                </option>
                {banks.map((name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))}
              </Select>
            )}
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
      {actions(pending)}
    </form>
    <Dialog
      open={waiting !== null}
      onClose={() => {
        setWaiting(null);
      }}
      title={t("codeTitle")}
      description={t("codeBody")}
    >
      <CodeForm
        pending={pending}
        onResend={() => {
          sendCode.mutate();
        }}
        onSubmit={(code) => {
          if (waiting) save.mutate({ ...waiting, otp_code: code });
        }}
      />
    </Dialog>
    </>
  );
}

/** Why money cannot be sent to the saved account yet. */
function AccountNotices({ account }: { account: PayoutAccount }) {
  const t = useTranslations("payoutAccount");
  const format = useFormat();
  return (
    <>
      {account.verified ? null : <Notice tone="warning">{t("nameMismatch", { name: account.expected_name })}</Notice>}
      {account.withdrawals_blocked_until ? (
        <Notice>{t("paused", { time: format.dateTime(account.withdrawals_blocked_until) })}</Notice>
      ) : null}
    </>
  );
}

function CodeForm({
  pending,
  onResend,
  onSubmit,
}: {
  pending: boolean;
  onResend: () => void;
  onSubmit: (code: string) => void;
}) {
  const t = useTranslations("payoutAccount");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  return (
    <form
      noValidate
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        const invalid = !OTP_CODE.test(code.trim());
        setError(invalid ? t("codeInvalid") : null);
        if (!invalid) onSubmit(code.trim());
      }}
    >
      <Field label={t("code")} error={error}>
        {(props) => (
          <Input
            {...props}
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={6}
            value={code}
            onChange={(event) => {
              setCode(event.target.value);
            }}
          />
        )}
      </Field>
      <DialogFooter>
        <Button type="button" variant="secondary" disabled={pending} onClick={onResend}>
          {t("codeResend")}
        </Button>
        <Button type="submit" disabled={pending}>
          {t("save")}
        </Button>
      </DialogFooter>
    </form>
  );
}
