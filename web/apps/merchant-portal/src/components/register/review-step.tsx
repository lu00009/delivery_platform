"use client";

import { unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation } from "@tanstack/react-query";
import { CheckCircle2, CircleAlert } from "lucide-react";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";

import { usePayoutAccount, usePayoutAccountSummary } from "@/components/payout-account-form";
import { api } from "@/lib/api";
import { useErrorToast } from "@/lib/errors";
import type { OwnerMerchant } from "@/lib/merchant";

import { hasRequiredLicence } from "./documents-step";
import type { Step } from "./register-wizard";

/** A checklist of what the review needs, then submit. */
export function ReviewStep({
  merchant,
  refresh,
  onEdit,
}: {
  merchant: OwnerMerchant;
  refresh: () => Promise<void>;
  onEdit: (step: Step) => void;
}) {
  const t = useTranslations("register");
  const tc = useTranslations("categories");
  const router = useRouter();
  const showError = useErrorToast();
  const payout = usePayoutAccount(merchant.id);
  const summary = usePayoutAccountSummary();
  const submit = useMutation({
    mutationFn: () =>
      unwrap(api.POST("/api/v1/merchants/{merchant_id}/submit", { params: { path: { merchant_id: merchant.id } } })),
    meta: { silent: true },
    onError: showError,
    onSuccess: async () => {
      toast.success(t("submitted"));
      await refresh();
      router.push("/status");
    },
  });

  const checks: { step: Step; label: string; value: string | null; ok: boolean }[] = [
    { step: "business", label: t("name"), value: merchant.name, ok: true },
    { step: "business", label: t("phone"), value: merchant.phone, ok: merchant.phone !== null },
    { step: "category", label: t("steps.category"), value: tc(merchant.category), ok: true },
    {
      step: "location",
      label: t("steps.location"),
      value: merchant.address_text,
      ok: merchant.latitude !== null && merchant.address_text !== null,
    },
    {
      step: "hours",
      label: t("steps.hours"),
      value: t("openDays", { count: merchant.hours.filter((h) => !h.closed).length }),
      ok: true,
    },
    {
      step: "payout",
      label: t("steps.payout"),
      value: payout.data ? summary(payout.data) : null,
      ok: Boolean(payout.data),
    },
    {
      step: "documents",
      label: t("steps.documents"),
      value: t("documentCount", { count: merchant.documents.length }),
      ok: hasRequiredLicence(merchant),
    },
  ];
  const ready = checks.every((check) => check.ok);
  const canSubmit = merchant.status === "draft" || merchant.status === "rejected";

  return (
    <div className="flex flex-col gap-4">
      <h2 className="font-display text-title">{t("steps.review")}</h2>
      <ul className="flex flex-col divide-y divide-border border-y border-border">
        {checks.map((check) => (
          <li key={check.label} className="flex flex-wrap items-center justify-between gap-3 py-3">
            <span className="flex items-center gap-3">
              {check.ok ? (
                <CheckCircle2 aria-label={t("complete")} className="size-4 shrink-0 text-success" />
              ) : (
                <CircleAlert aria-label={t("missing")} className="size-4 shrink-0 text-error" />
              )}
              <span className="flex flex-col">
                <span className="text-body-sm font-medium">{check.label}</span>
                <span className="text-caption font-normal text-text-secondary">{check.value ?? t("missing")}</span>
              </span>
            </span>
            <Button
              variant="link"
              onClick={() => {
                onEdit(check.step);
              }}
            >
              {t("edit")}
            </Button>
          </li>
        ))}
      </ul>
      <p className="text-body-sm text-text-secondary">{t("submitHint")}</p>
      <div className="flex justify-end">
        <Button
          disabled={!ready || !canSubmit || submit.isPending}
          onClick={() => {
            submit.mutate();
          }}
        >
          {merchant.status === "rejected" ? t("resubmit") : t("submit")}
        </Button>
      </div>
    </div>
  );
}
