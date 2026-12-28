import type { ReactNode } from "react";

import { cn } from "../lib/cn";

export type Tone = "neutral" | "info" | "success" | "warning" | "error";

const DOTS: Record<Tone, string> = {
  neutral: "bg-text-secondary",
  info: "bg-info",
  success: "bg-success",
  warning: "bg-warning",
  error: "bg-error",
};

/**
 * A small status badge: neutral text in a thin outline, with a dot in the
 * tone's color. The text always says the status; the dot only helps scanning.
 */
export function Badge({ tone = "neutral", className, children }: { tone?: Tone; className?: string; children: ReactNode }) {
  return (
    <span
      className={cn(
        "inline-flex w-fit shrink-0 items-center gap-1.5 whitespace-nowrap rounded-chip border border-border bg-surface px-2 py-0.5 text-caption text-text",
        className,
      )}
    >
      <span aria-hidden className={cn("size-1.5 shrink-0 rounded-chip", DOTS[tone])} />
      {children}
    </span>
  );
}

/** A number next to a tab or a menu item, e.g. how many orders are waiting. */
export function CountBadge({ urgent = false, children }: { urgent?: boolean; children: ReactNode }) {
  return (
    <span
      className={cn(
        "inline-flex min-w-5 items-center justify-center rounded-chip px-1.5 py-0.5 text-caption tabular-nums",
        urgent ? "bg-accent text-on-accent" : "bg-surface-2 text-text",
      )}
    >
      {children}
    </span>
  );
}
