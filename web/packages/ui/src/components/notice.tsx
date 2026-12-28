import { CircleAlert, CircleCheck, Info, type LucideIcon, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "../lib/cn";

type NoticeTone = "info" | "success" | "warning" | "error";

const ICONS: Record<NoticeTone, [LucideIcon, string]> = {
  info: [Info, "text-info"],
  success: [CircleCheck, "text-success"],
  warning: [TriangleAlert, "text-warning"],
  error: [CircleAlert, "text-error"],
};

/** A message in the page (not a toast): the tone colors only its icon. */
export function Notice({
  tone = "info",
  icon,
  action,
  role,
  className,
  children,
}: {
  tone?: NoticeTone;
  /** Instead of the tone's own icon. */
  icon?: LucideIcon;
  action?: ReactNode;
  role?: "alert" | "status";
  className?: string;
  children: ReactNode;
}) {
  const [ToneIcon, color] = ICONS[tone];
  const Icon = icon ?? ToneIcon;
  return (
    <div
      role={role}
      className={cn(
        "flex flex-wrap items-center gap-x-3 gap-y-2 rounded-card border border-border bg-surface px-4 py-3 text-body-sm",
        className,
      )}
    >
      <Icon aria-hidden className={cn("size-4 shrink-0", color)} />
      <div className="min-w-0 flex-1 basis-48">{children}</div>
      {action}
    </div>
  );
}
