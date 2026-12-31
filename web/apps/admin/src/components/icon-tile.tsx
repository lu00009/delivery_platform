import { cn } from "@adamago/ui/lib/cn";
import type { LucideIcon } from "lucide-react";

/** Color of a tile. One color per subject everywhere: customers blue, stores orange, couriers green. */
export type TileTone = "neutral" | "primary" | "accent" | "info" | "success" | "warning" | "error";

const TONES: Record<TileTone, string> = {
  neutral: "bg-surface-2 text-text",
  primary: "bg-primary/15 text-action",
  accent: "bg-accent/15 text-accent-text",
  info: "bg-info/10 text-info",
  success: "bg-success/10 text-success",
  warning: "bg-warning/15 text-warning",
  error: "bg-error/10 text-error",
};

/** A decorative icon on a soft tint, next to a title or a figure that says the same in words. */
export function IconTile({
  icon: Icon,
  tone = "neutral",
  size = "md",
}: {
  icon: LucideIcon;
  tone?: TileTone;
  size?: "sm" | "md" | "lg";
}) {
  return (
    <span
      aria-hidden
      className={cn(
        "inline-flex shrink-0 items-center justify-center rounded-input",
        size === "sm" ? "size-7" : size === "md" ? "size-9" : "size-11",
        TONES[tone],
      )}
    >
      <Icon className={size === "lg" ? "size-6" : size === "md" ? "size-5" : "size-4"} />
    </span>
  );
}
