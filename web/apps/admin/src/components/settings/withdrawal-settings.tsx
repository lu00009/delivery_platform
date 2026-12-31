"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/card";
import { Field } from "@adamago/ui/components/field";
import { Input } from "@adamago/ui/components/input";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Wallet } from "lucide-react";
import { useTranslations } from "next-intl";
import { type SubmitEvent, useState } from "react";

import { api } from "@/lib/api";

import {
  toWithdrawalDraft,
  validateWithdrawals,
  WITHDRAWAL_FIELDS,
  WITHDRAWAL_LIMITS,
  type WithdrawalDraft,
  type WithdrawalErrors,
  type WithdrawalField,
  withdrawalBody,
} from "./withdrawal-fields";

/** The rules of courier and merchant withdrawals: their own PUT, saved as a new settings version. */
export function WithdrawalSettings({
  current,
  queryKey,
}: {
  current: Schemas["PlatformSettingsOut"];
  queryKey: readonly unknown[];
}) {
  const t = useTranslations("settings");
  const tw = useTranslations("withdrawalSettings");
  const client = useQueryClient();
  const initial = toWithdrawalDraft(current.withdrawals);
  const [draft, setDraft] = useState<WithdrawalDraft>(initial);
  const [errors, setErrors] = useState<WithdrawalErrors>({});
  const changed = WITHDRAWAL_FIELDS.some((field) => draft[field] !== initial[field]);

  const mutation = useMutation({
    mutationFn: (body: Schemas["WithdrawalSettingsValues"]) =>
      unwrap(api.PUT("/api/v1/admin/settings/withdrawals", { body })),
    onSuccess: (saved) => {
      client.setQueryData(queryKey, saved);
      toast.success(t("saved", { version: saved.version }));
    },
  });

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const found = validateWithdrawals(draft);
    setErrors(found);
    if (Object.keys(found).length > 0) {
      toast.error(t("fixErrors"));
      return;
    }
    mutation.mutate(withdrawalBody(draft));
  }

  function errorText(field: WithdrawalField): string | null {
    const error = errors[field];
    if (!error) return null;
    return tw(`error.${error}`, error === "perDay" ? WITHDRAWAL_LIMITS.perDay : WITHDRAWAL_LIMITS.minimumEtb);
  }

  return (
    <form noValidate onSubmit={submit} className="flex flex-col gap-6" aria-label={tw("title")}>
      <Card>
        <CardHeader>
          <CardTitle icon={Wallet}>{tw("title")}</CardTitle>
          <CardDescription>{tw("hint")}</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {WITHDRAWAL_FIELDS.map((field) => (
            <Field key={field} label={tw(`field.${field}`)} error={errorText(field)}>
              {(props) => (
                <Input
                  {...props}
                  inputMode={field === "max_withdrawals_per_day" ? "numeric" : "decimal"}
                  value={draft[field]}
                  onChange={(event) => {
                    setDraft({ ...draft, [field]: event.target.value });
                  }}
                />
              )}
            </Field>
          ))}
        </CardContent>
      </Card>
      <div className="flex flex-wrap justify-end gap-2">
        <Button
          type="button"
          variant="ghost"
          disabled={!changed}
          onClick={() => {
            setDraft(initial);
            setErrors({});
          }}
        >
          {t("discard")}
        </Button>
        <Button type="submit" disabled={!changed || mutation.isPending}>
          {tw("save")}
        </Button>
      </div>
    </form>
  );
}
