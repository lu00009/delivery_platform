import { cn } from "@adamago/ui/lib/cn";

type Tone = "neutral" | "info" | "success" | "warning" | "error";

const TONES: Record<Tone, string> = {
  neutral: "bg-surface-2 text-text-secondary",
  info: "bg-info/15 text-info",
  success: "bg-success/15 text-success",
  warning: "bg-warning/20 text-text",
  error: "bg-error/15 text-error",
};

const STATUS_TONES: Record<string, Tone> = {
  draft: "neutral",
  submitted: "info",
  approved: "success",
  active: "success",
  delivered: "success",
  rejected: "error",
  suspended: "error",
  cancelled: "error",
  failed: "error",
  deleted: "neutral",
};

/** A status chip; `label` is the human text, `status` picks the colour. */
export function StatusBadge({ status, label }: { status: string; label: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-chip px-2 py-1 text-caption font-semibold",
        TONES[STATUS_TONES[status] ?? "neutral"],
      )}
    >
      {label}
    </span>
  );
}
