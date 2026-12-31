"use client";

import { EmptyState } from "@adamago/ui/components/states";
import { FieldError } from "@adamago/ui/components/field";
import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { useMutation, useQuery } from "@tanstack/react-query";
import { CheckCircle2, Loader2, XCircle } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { browserApi, newIdempotencyKey } from "@/lib/browser-api";
import { type PendingPayment, savePendingPayment, usePendingPayment } from "@/lib/pending-payment";
import { useShopErrorText } from "@/lib/shop-errors";

import { LoadError } from "./states";

const POLL_MS = 2_000;
const SLOW_POLL_MS = 10_000;
const SLOW_AFTER_MS = 2 * 60_000;

/**
 * After the provider's page. Whatever the provider put in the URL is ignored:
 * the payment remembered before leaving is polled on the API until its
 * status is final.
 */
export function PaymentReturn() {
  const t = useTranslations("payment");
  const shopError = useShopErrorText();
  const pending = usePendingPayment();
  const [startedAt] = useState(() => Date.now());

  const status = useQuery({
    queryKey: ["payment-status", pending?.paymentId],
    queryFn: () =>
      unwrap(
        browserApi.GET("/api/v1/payments/{payment_id}/status", {
          params: { path: { payment_id: pending?.paymentId ?? "" } },
        }),
      ),
    enabled: Boolean(pending),
    refetchInterval: (query) =>
      query.state.data?.is_final ? false : Date.now() - startedAt > SLOW_AFTER_MS ? SLOW_POLL_MS : POLL_MS,
    refetchIntervalInBackground: false,
    staleTime: 0,
  });

  // The cookie is not cleared on success: coming back here shows the result again (it expires).
  const final = status.data?.is_final ?? false;

  // A failed or cancelled payment: start a new one for the same checkout.
  const retry = useMutation({
    mutationFn: async (current: PendingPayment) => {
      const payment = await unwrap(
        browserApi.POST("/api/v1/payments/initiate", {
          params: { header: { "Idempotency-Key": newIdempotencyKey() } },
          body: { checkout_group_id: current.checkoutGroupId, return_to: "web" },
        }),
      );
      savePendingPayment({ ...current, paymentId: payment.payment_id });
      return payment;
    },
    onSuccess: (payment) => {
      window.location.assign(payment.checkout_url);
    },
    meta: { silent: true },
  });

  if (pending === undefined) return <Waiting label={t("checking")} />;
  if (pending === null) {
    return (
      <EmptyState
        title={t("noneTitle")}
        body={t("noneBody")}
        action={
          <Button asChild variant="secondary">
            <Link href="/orders">{t("toOrders")}</Link>
          </Button>
        }
      />
    );
  }
  if (status.isError && !status.data) return <LoadError error={status.error} onRetry={() => void status.refetch()} />;
  if (!status.data || !final) return <Waiting label={t("confirming")} />;

  const outcome: Schemas["PaymentStatus"] = status.data.status;
  if (outcome === "succeeded") {
    return (
      <div className="flex flex-col items-center gap-4 text-center" data-testid="payment-result" data-status={outcome}>
        <CheckCircle2 className="size-8 text-success" aria-hidden />
        <h2 className="font-display text-title">{t("succeeded")}</h2>
        <p className="text-body-sm text-text-secondary">{t("succeededBody")}</p>
        <div className="flex flex-wrap justify-center gap-2">
          {pending.orderIds.map((id, index) => (
            <Button key={id} asChild>
              <Link href={`/orders/${id}`} data-testid="track-order">
                {pending.orderIds.length > 1 ? t("trackOrderN", { n: index + 1 }) : t("trackOrder")}
              </Link>
            </Button>
          ))}
        </div>
      </div>
    );
  }
  return (
    <div className="flex flex-col items-center gap-4 text-center" data-testid="payment-result" data-status={outcome}>
      <XCircle className="size-8 text-error" aria-hidden />
      <h2 className="font-display text-title">{t("failed")}</h2>
      <p className="text-body-sm text-text-secondary">{t("failedBody")}</p>
      {retry.isError ? (
        <FieldError>
          {shopError(retry.error)}
        </FieldError>
      ) : null}
      <div className="flex flex-wrap justify-center gap-2">
        <Button disabled={retry.isPending} onClick={() => { retry.mutate(pending); }}>
          {t("tryAgain")}
        </Button>
        <Button asChild variant="secondary">
          <Link href="/orders">{t("toOrders")}</Link>
        </Button>
      </div>
    </div>
  );
}

function Waiting({ label }: { label: string }) {
  return (
    <div role="status" className="flex flex-col items-center gap-3 py-8 text-center">
      <Loader2 className="size-6 animate-spin text-text-secondary motion-reduce:animate-none" aria-hidden />
      <p className="text-label">{label}</p>
    </div>
  );
}
