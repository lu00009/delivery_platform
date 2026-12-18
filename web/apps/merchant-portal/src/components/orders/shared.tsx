"use client";

import type { Schemas } from "@adamago/api-client";
import { cn } from "@adamago/ui/lib/cn";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

type OrderStatus = Schemas["OrderStatus"];

export const orderKeys = {
  list: (merchantId: string, status: OrderStatus, day: string | null) => ["orders", merchantId, status, day] as const,
  detail: (orderId: string) => ["orders", "detail", orderId] as const,
};

/** A clock that ticks every second (countdowns). */
export function useNow(): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => {
      setNow(Date.now());
    }, 1000);
    return () => {
      clearInterval(timer);
    };
  }, []);
  return now;
}

/** Time left before the platform rejects an unanswered order. */
export function Countdown({ deadline }: { deadline: string }) {
  const t = useTranslations("orders");
  const now = useNow();
  const left = Math.max(0, Math.floor((new Date(deadline).getTime() - now) / 1000));
  const time = `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`;
  return (
    <span className={cn("text-caption font-semibold", left < 60 ? "text-error" : "text-warning")}>
      {left > 0 ? t("autoRejectIn", { time }) : t("autoRejecting")}
    </span>
  );
}
