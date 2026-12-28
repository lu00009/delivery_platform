"use client";

import { Button } from "@adamago/ui/components/button";
import { CircleAlert, CircleCheck, Clock, FilePen, PauseCircle } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";

import { PageHeader } from "@adamago/ui/components/page-header";
import { useFormat } from "@/lib/format";
import { useMerchant } from "@/lib/merchant";

/** Where the registration stands; a rejection shows the admin's reason and a way to fix and resubmit. */
export function StatusPanel() {
  const t = useTranslations("status");
  const format = useFormat();
  const { owner, refresh } = useMerchant();
  if (!owner) return null;

  const icon = {
    draft: <FilePen aria-hidden className="size-5 shrink-0 text-text-secondary" />,
    submitted: <Clock aria-hidden className="size-5 shrink-0 text-warning" />,
    approved: <CircleCheck aria-hidden className="size-5 shrink-0 text-success" />,
    rejected: <CircleAlert aria-hidden className="size-5 shrink-0 text-error" />,
    suspended: <PauseCircle aria-hidden className="size-5 shrink-0 text-error" />,
  }[owner.status];

  return (
    <div className="flex flex-col gap-5">
      <PageHeader title={t("title")} />
      <section className="flex flex-col max-w-3xl gap-4 rounded-card border border-border bg-surface p-4 sm:p-5">
        <div className="flex items-start gap-3">
          {icon}
          <div className="flex flex-col gap-1">
            <h2 className="font-display text-title">{t(`${owner.status}.title`)}</h2>
            <p className="text-body-sm text-text-secondary">{t(`${owner.status}.body`)}</p>
            <p className="text-caption font-normal text-text-secondary">{t("updated", { date: format.dateTime(owner.updated_at) })}</p>
          </div>
        </div>
        {owner.status === "rejected" && owner.rejection_reason ? (
          <div className="border-l-2 border-error pl-3 text-body-sm">
            <p className="font-medium">{t("reasonTitle")}</p>
            <p className="whitespace-pre-line text-text-secondary">{owner.rejection_reason}</p>
          </div>
        ) : null}
        <div className="flex flex-wrap gap-2">
          {owner.status === "draft" ? (
            <Button asChild>
              <Link href="/register">{t("continue")}</Link>
            </Button>
          ) : null}
          {owner.status === "rejected" ? (
            <Button asChild>
              <Link href="/register?step=review">{t("fixAndResubmit")}</Link>
            </Button>
          ) : null}
          {owner.status === "approved" ? (
            <Button asChild>
              <Link href="/orders">{t("goToOrders")}</Link>
            </Button>
          ) : null}
          {owner.status === "submitted" ? (
            <Button
              variant="secondary"
              onClick={() => {
                void refresh();
              }}
            >
              {t("checkAgain")}
            </Button>
          ) : null}
        </div>
      </section>
    </div>
  );
}
