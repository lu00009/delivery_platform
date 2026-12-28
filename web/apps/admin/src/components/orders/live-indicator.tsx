"use client";

import { cn } from "@adamago/ui/lib/cn";
import { useTranslations } from "next-intl";

import { useRealtimeState } from "@/lib/realtime";

/** "Live" while the socket is open; "Refreshing every 15 s" while pages poll instead. */
export function LiveIndicator() {
  const t = useTranslations("realtime");
  const state = useRealtimeState();
  return (
    <span role="status" className="inline-flex items-center gap-1.5 text-caption text-text-secondary">
      <span
        aria-hidden
        className={cn(
          "size-1.5 rounded-chip",
          state === "live" ? "bg-success" : state === "connecting" ? "bg-warning" : "bg-text-secondary",
        )}
      />
      {t(state)}
    </span>
  );
}
