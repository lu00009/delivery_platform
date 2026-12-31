"use client";

import { unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Stat } from "@/components/card";
import { Field } from "@adamago/ui/components/field";
import { Input } from "@adamago/ui/components/input";
import { Notice } from "@adamago/ui/components/notice";
import { Skeleton } from "@adamago/ui/components/skeleton";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Landmark, Send } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { FormDialog } from "@/components/form-dialog";
import { QueryError } from "@/components/query-state";
import { api } from "@/lib/api";
import { formatDateTime, formatSantim, parseEtb } from "@/lib/format";
import { Can } from "@/lib/permissions";

const NOTE_MAX = 500;

/** Do the open payouts fit in the platform's bank account, as finance last reported it? */
export function FundsCheck() {
  const t = useTranslations("finance.funds");
  const query = useQuery({
    queryKey: ["admin", "finance", "funds-check"],
    queryFn: () => unwrap(api.GET("/api/v1/admin/payouts/funds-check")),
  });
  if (query.isPending) return <Skeleton className="mb-4 h-24" />;
  if (query.isError) return <QueryError error={query.error} onRetry={() => void query.refetch()} />;
  const funds = query.data;
  const reported = funds.bank_balance_santim;
  const shortfall = funds.shortfall_santim;
  return (
    <section aria-label={t("title")} className="mb-4 flex flex-col gap-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <Stat
          icon={Send}
          tone="warning"
          label={t("needed")}
          value={formatSantim(funds.open_santim)}
          hint={t("openPayouts", { count: funds.open_count })}
        />
        <Stat
          icon={Landmark}
          tone="primary"
          label={t("inBank")}
          value={reported === null ? "—" : formatSantim(reported - funds.paid_since_santim)}
          hint={
            reported === null
              ? t("neverReported")
              : t("reported", {
                  amount: formatSantim(reported),
                  name: funds.reported_by ?? "—",
                  time: formatDateTime(funds.reported_at),
                })
          }
        />
      </div>
      <Notice
        tone={shortfall === null ? "info" : shortfall > 0 ? "error" : "success"}
        role={shortfall ? "alert" : undefined}
        action={
          <Can permission="finance.payout">
            <ReportFundsDialog />
          </Can>
        }
      >
        {shortfall === null
          ? t("reportFirst")
          : shortfall > 0
            ? t("short", { amount: formatSantim(shortfall) })
            : t("enough")}
      </Notice>
    </section>
  );
}

function ReportFundsDialog() {
  const t = useTranslations("finance.funds");
  const tf = useTranslations("finance");
  const client = useQueryClient();
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const mutation = useMutation({
    mutationFn: (santim: number) =>
      unwrap(
        api.POST("/api/v1/admin/payouts/funds-check", {
          body: { balance_santim: santim, note: note.trim() || null },
        }),
      ),
    onSuccess: (saved) => {
      client.setQueryData(["admin", "finance", "funds-check"], saved);
      toast.success(t("saved"));
    },
  });
  return (
    <FormDialog
      title={t("reportTitle")}
      description={t("reportBody")}
      confirmLabel={t("save")}
      pending={mutation.isPending}
      onOpen={() => {
        setAmount("");
        setNote("");
        setError(null);
      }}
      onSubmit={() => {
        const santim = parseEtb(amount);
        if (santim === null) {
          setError(tf("amountInvalid"));
          return false;
        }
        return mutation.mutateAsync(santim);
      }}
      trigger={(open) => (
        <Button size="sm" variant="secondary" onClick={open}>
          {t("report")}
        </Button>
      )}
    >
      <Field label={tf("amountEtb")} error={error}>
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
      <Field label={tf("noteOptional")}>
        {(props) => (
          <Input
            {...props}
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
