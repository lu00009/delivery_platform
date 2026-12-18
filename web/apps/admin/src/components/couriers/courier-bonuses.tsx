"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Card, CardContent, CardHeader, CardTitle } from "@adamago/ui/components/card";
import { Input } from "@adamago/ui/components/input";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { Field, FormDialog } from "@/components/form-dialog";
import { QueryError } from "@/components/query-state";
import { api } from "@/lib/api";
import { formatDateTime, formatSantim, parseEtb } from "@/lib/format";
import { Can } from "@/lib/permissions";

type Bonus = Schemas["AdminCourierBonusOut"];

/** MAX_BONUS_SANTIM on the API: ETB 10,000 per bonus. */
const MAX_BONUS_SANTIM = 1_000_000;
const REASON_MAX = 200;
const PAGE_SIZE = 20;

function bonusesKey(courierId: string) {
  return ["admin", "couriers", "bonuses", courierId];
}

/** A courier's bonuses (finance.view) and "Give bonus" (finance.payout). */
export function CourierBonuses({ courierId, courierName }: { courierId: string; courierName: string }) {
  const t = useTranslations("bonuses");
  const query = useQuery({
    queryKey: bonusesKey(courierId),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/admin/couriers/{courier_id}/bonuses", {
          params: { path: { courier_id: courierId }, query: { page_size: PAGE_SIZE } },
        }),
      ),
  });

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
        <CardTitle>{t("title")}</CardTitle>
        <Can permission="finance.payout">
          <GiveBonusDialog courierId={courierId} courierName={courierName} />
        </Can>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <p className="text-body-sm text-text-secondary">{t("explainer")}</p>
        {query.isPending ? (
          <div className="flex flex-col gap-2" aria-busy="true" aria-label={t("loading")}>
            <div className="h-10 animate-pulse rounded-control bg-surface-sunken" />
            <div className="h-10 animate-pulse rounded-control bg-surface-sunken" />
          </div>
        ) : query.isError ? (
          <QueryError error={query.error} onRetry={() => void query.refetch()} />
        ) : query.data.items.length === 0 ? (
          <p className="text-body-sm text-text-secondary">{t("empty")}</p>
        ) : (
          <BonusTable bonuses={query.data.items} more={query.data.has_next} />
        )}
      </CardContent>
    </Card>
  );
}

function BonusTable({ bonuses, more }: { bonuses: Bonus[]; more: boolean }) {
  const t = useTranslations("bonuses");
  return (
    <>
      <div className="overflow-x-auto">
        <table className="w-full text-body-sm">
          <thead>
            <tr className="border-b border-border text-left text-text-secondary">
              <th scope="col" className="py-2 pr-4 font-medium">
                {t("date")}
              </th>
              <th scope="col" className="py-2 pr-4 text-right font-medium">
                {t("amount")}
              </th>
              <th scope="col" className="py-2 pr-4 font-medium">
                {t("reason")}
              </th>
              <th scope="col" className="py-2 font-medium">
                {t("grantedBy")}
              </th>
            </tr>
          </thead>
          <tbody>
            {bonuses.map((bonus) => (
              <tr key={bonus.id} className="border-b border-border last:border-0">
                <td className="py-2 pr-4 whitespace-nowrap">{formatDateTime(bonus.created_at)}</td>
                <td className="py-2 pr-4 text-right whitespace-nowrap tabular-nums">
                  {formatSantim(bonus.amount_santim)}
                </td>
                <td className="py-2 pr-4">{bonus.reason}</td>
                <td className="py-2">{bonus.granted_by_name ?? t("unknownAdmin")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {more ? <p className="text-caption text-text-secondary">{t("latestOnly", { count: PAGE_SIZE })}</p> : null}
    </>
  );
}

function GiveBonusDialog({ courierId, courierName }: { courierId: string; courierName: string }) {
  const t = useTranslations("bonuses");
  const client = useQueryClient();
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");
  const [key, setKey] = useState("");
  const [errors, setErrors] = useState<{ amount: string | null; reason: string | null }>({
    amount: null,
    reason: null,
  });

  const mutation = useMutation({
    mutationFn: (body: Schemas["CourierBonusIn"]) =>
      unwrap(
        api.POST("/api/v1/admin/couriers/{courier_id}/bonuses", {
          params: { path: { courier_id: courierId }, header: { "Idempotency-Key": key } },
          body,
        }),
      ),
    onSuccess: async (bonus) => {
      toast.success(t("granted", { amount: formatSantim(bonus.amount_santim), name: courierName }));
      await Promise.all([
        client.invalidateQueries({ queryKey: bonusesKey(courierId) }),
        client.invalidateQueries({ queryKey: ["admin", "finance"] }),
      ]);
    },
  });

  return (
    <FormDialog
      title={t("giveTitle", { name: courierName })}
      description={t("giveBody")}
      confirmLabel={t("give")}
      pending={mutation.isPending}
      onOpen={() => {
        setAmount("");
        setReason("");
        setErrors({ amount: null, reason: null });
        // One key per dialog: a retry after a network error cannot pay twice.
        setKey(crypto.randomUUID());
      }}
      onSubmit={() => {
        const santim = parseEtb(amount);
        const next = {
          amount:
            santim === null || santim <= 0 || santim > MAX_BONUS_SANTIM
              ? t("amountInvalid", { max: formatSantim(MAX_BONUS_SANTIM) })
              : null,
          reason: reason.trim() ? null : t("reasonRequired"),
        };
        setErrors(next);
        if (next.amount || next.reason || santim === null) return false;
        return mutation.mutateAsync({ amount_santim: santim, reason: reason.trim() });
      }}
      trigger={(open) => (
        <Button size="sm" onClick={open}>
          {t("give")}
        </Button>
      )}
    >
      <Field label={t("amountEtb")} error={errors.amount}>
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
      <Field label={t("reason")} hint={t("reasonHint")} error={errors.reason}>
        {(props) => (
          <Input
            {...props}
            maxLength={REASON_MAX}
            value={reason}
            onChange={(event) => {
              setReason(event.target.value);
            }}
          />
        )}
      </Field>
    </FormDialog>
  );
}
