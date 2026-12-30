"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Dialog, DialogFooter } from "@adamago/ui/components/dialog";
import { Field } from "@adamago/ui/components/field";
import { Input } from "@adamago/ui/components/input";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { type SubmitEvent, useState } from "react";

import { usePayoutAccountSummary } from "@/components/payout-account-form";
import { api } from "@/lib/api";
import { useErrorToast } from "@/lib/errors";
import { useFormat } from "@/lib/format";
import { santimToInput } from "@/lib/money";
import { checkWithdrawal } from "@/lib/withdrawal";

import { earningsKey } from "./earnings-page";

type Props = {
  merchantId: string;
  summary: Schemas["PayoutSummaryOut"];
  open: boolean;
  onClose: () => void;
};

/** How much to withdraw. The whole available balance is filled in. */
export function WithdrawDialog(props: Props) {
  const t = useTranslations("earnings");
  return (
    <Dialog open={props.open} onClose={props.onClose} title={t("withdraw")}>
      <WithdrawForm {...props} />
    </Dialog>
  );
}

/** Mounted each time the dialog opens, so each withdrawal has its own Idempotency-Key. */
function WithdrawForm({ merchantId, summary, onClose }: Props) {
  const t = useTranslations("earnings");
  const tc = useTranslations("common");
  const format = useFormat();
  const describe = usePayoutAccountSummary();
  const client = useQueryClient();
  const showError = useErrorToast();
  const [amount, setAmount] = useState(santimToInput(summary.available_santim));
  const [error, setError] = useState<string | null>(null);
  // One key per amount: a double click or a retry after a timeout withdraws once.
  const [key, setKey] = useState(() => crypto.randomUUID());
  const checked = checkWithdrawal(amount, summary);
  const mutation = useMutation({
    mutationFn: (santim: number) =>
      unwrap(
        api.POST("/api/v1/merchant/payouts/withdraw", {
          params: { query: { merchant_id: merchantId }, header: { "Idempotency-Key": key } },
          body: { amount_santim: santim },
        }),
      ),
    meta: { silent: true },
    onError: showError,
    onSuccess: async () => {
      toast.success(t("withdrawn"));
      onClose();
      await client.invalidateQueries({ queryKey: earningsKey(merchantId) });
    },
  });

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if ("error" in checked) {
      setError(
        t(`amountErrors.${checked.error}`, {
          min: format.money(summary.min_withdrawal_santim),
          max: format.money(summary.available_santim),
        }),
      );
      return;
    }
    setError(null);
    mutation.mutate(checked.santim);
  }

  return (
    <form noValidate onSubmit={submit} className="flex flex-col gap-4">
      <Field
        label={t("amountEtb")}
        hint={t("amountHint", {
          min: format.money(summary.min_withdrawal_santim),
          max: format.money(summary.available_santim),
        })}
        error={error}
      >
        {(props) => (
          <Input
            {...props}
            inputMode="decimal"
            autoComplete="off"
            value={amount}
            onChange={(event) => {
              setAmount(event.target.value);
              setKey(crypto.randomUUID());
            }}
          />
        )}
      </Field>
      <dl className="flex flex-col gap-1 text-body-sm">
        {summary.withdrawal_fee_santim > 0 ? (
          <Row label={t("fee")} value={format.money(summary.withdrawal_fee_santim)} />
        ) : null}
        <Row label={t("youReceive")} value={"error" in checked ? "—" : format.money(checked.receive)} />
        {summary.payout_account ? <Row label={t("sentTo")} value={describe(summary.payout_account)} /> : null}
        <Row label={t("leftToday")} value={format.count(summary.withdrawals_left_today)} />
      </dl>
      <DialogFooter>
        <Button type="button" variant="secondary" onClick={onClose}>
          {tc("cancel")}
        </Button>
        <Button type="submit" disabled={mutation.isPending}>
          {t("withdraw")}
        </Button>
      </DialogFooter>
    </form>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-4">
      <dt className="text-text-secondary">{label}</dt>
      <dd className="text-right font-medium">{value}</dd>
    </div>
  );
}
