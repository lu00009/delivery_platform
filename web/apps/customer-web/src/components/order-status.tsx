"use client";

import type { Schemas } from "@adamago/api-client";
import { cn } from "@adamago/ui/lib/cn";
import { Check } from "lucide-react";
import { useTranslations } from "next-intl";

export type OrderStatus = Schemas["OrderStatus"];

export const TERMINAL_STATUSES: readonly OrderStatus[] = ["delivered", "cancelled", "rejected", "failed"];
const FAILED: readonly OrderStatus[] = ["cancelled", "rejected", "failed"];

/** The happy path, in order; the timeline marks how far the order got. */
const STEPS: readonly OrderStatus[] = [
  "pending_payment",
  "payment_confirmed",
  "accepted",
  "preparing",
  "ready_for_pickup",
  "courier_assigned",
  "picked_up",
  "on_the_way",
  "delivered",
];

export function StatusBadge({ status }: { status: OrderStatus }) {
  const t = useTranslations("orders.status");
  return (
    <span
      className={cn(
        "rounded-chip px-2 py-0.5 text-caption font-medium",
        status === "delivered" && "bg-success/15 text-success",
        FAILED.includes(status) && "bg-error/15 text-error",
        !TERMINAL_STATUSES.includes(status) && "bg-brand-soft text-brand-pressed",
      )}
    >
      {t(status)}
    </span>
  );
}

export function StatusTimeline({ status }: { status: OrderStatus }) {
  const t = useTranslations("orders.status");
  if (FAILED.includes(status)) return null;
  const reached = STEPS.indexOf(status);
  return (
    <ol className="flex flex-col gap-2" aria-label={t("timeline")}>
      {STEPS.slice(1).map((step) => {
        const index = STEPS.indexOf(step);
        const done = index <= reached;
        const current = index === reached;
        return (
          <li key={step} className="flex items-center gap-3" aria-current={current ? "step" : undefined}>
            <span
              className={cn(
                "flex size-6 shrink-0 items-center justify-center rounded-full border-2",
                done ? "border-action bg-action text-on-action" : "border-border",
              )}
            >
              {done ? <Check className="size-4" aria-hidden /> : null}
            </span>
            <span className={cn("text-body-sm", current ? "font-medium text-text" : done ? "text-text" : "text-text-secondary")}>
              {t(step)}
            </span>
          </li>
        );
      })}
    </ol>
  );
}
