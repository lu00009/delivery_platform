"use client";

import { Field } from "@adamago/ui/components/field";
import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { FormDialog } from "@/components/form-dialog";
import { formatHundredths, parseHundredths } from "@/components/settings/settings-fields";
import { api } from "@/lib/api";

type Merchant = Schemas["MerchantAdminOut"];

/** The platform's limit on any commission rate (MAX_COMMISSION_RATE_BPS). */
const MAX_PERCENT = 50;

/** Set this merchant's own commission %, or go back to the platform default. */
export function CommissionDialog({ merchant }: { merchant: Merchant }) {
  const t = useTranslations("merchants");
  const client = useQueryClient();
  const [useDefault, setUseDefault] = useState(true);
  const [percent, setPercent] = useState("");
  const [error, setError] = useState<string | null>(null);

  const mutation = useMutation({
    mutationFn: (commission_rate_bps: number | null) =>
      unwrap(
        api.PUT("/api/v1/admin/merchants/{merchant_id}/commission", {
          params: { path: { merchant_id: merchant.id } },
          body: { commission_rate_bps },
        }),
      ),
    onSuccess: async (updated) => {
      toast.success(t("commissionSaved"));
      client.setQueryData(["admin", "merchants", "detail", merchant.id], updated);
      await client.invalidateQueries({ queryKey: ["admin", "merchants", "list"] });
    },
  });

  return (
    <FormDialog
      title={t("commissionTitle", { name: merchant.name })}
      description={t("commissionBody")}
      confirmLabel={t("commissionSave")}
      pending={mutation.isPending}
      onOpen={() => {
        const own = merchant.commission_rate_bps;
        setUseDefault(own === null);
        setPercent(own === null ? "" : formatHundredths(own));
        setError(null);
      }}
      onSubmit={() => {
        if (useDefault) return mutation.mutateAsync(null);
        const bps = parseHundredths(percent);
        if (bps === null || bps < 0 || bps > MAX_PERCENT * 100) {
          setError(t("commissionInvalid", { max: MAX_PERCENT }));
          return false;
        }
        setError(null);
        return mutation.mutateAsync(bps);
      }}
      trigger={(open) => (
        <Button size="sm" variant="secondary" onClick={open}>
          {t("commissionChange")}
        </Button>
      )}
    >
      <fieldset className="flex flex-col gap-2">
        <legend className="sr-only">{t("commission")}</legend>
        <label className="flex items-center gap-2 text-body-sm">
          <input
            type="radio"
            name="commission-mode"
            checked={useDefault}
            onChange={() => {
              setUseDefault(true);
            }}
          />
          {t("commissionUseDefault")}
        </label>
        <label className="flex items-center gap-2 text-body-sm">
          <input
            type="radio"
            name="commission-mode"
            checked={!useDefault}
            onChange={() => {
              setUseDefault(false);
            }}
          />
          {t("commissionUseOwn")}
        </label>
      </fieldset>
      {useDefault ? null : (
        <Field label={t("commissionPercent")} hint={t("commissionHint", { max: MAX_PERCENT })} error={error}>
          {(props) => (
            <Input
              {...props}
              inputMode="decimal"
              value={percent}
              onChange={(event) => {
                setPercent(event.target.value);
              }}
            />
          )}
        </Field>
      )}
    </FormDialog>
  );
}
