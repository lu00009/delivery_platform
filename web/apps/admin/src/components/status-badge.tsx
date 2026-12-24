import { cn } from "@adamago/ui/lib/cn";
import { CircleCheck } from "lucide-react";

type Tone = "neutral" | "info" | "success" | "warning" | "error";

const TONES: Record<Tone, string> = {
  neutral: "bg-surface text-text-secondary ring-1 ring-inset ring-current",
  info: "bg-surface text-info ring-1 ring-inset ring-current",
  success: "bg-surface text-success ring-1 ring-inset ring-current",
  warning: "bg-warning/20 text-text",
  error: "bg-surface text-error ring-1 ring-inset ring-current",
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
  const tone = STATUS_TONES[status] ?? "neutral";
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-chip px-2 py-1 text-caption font-semibold",
        TONES[tone],
      )}
    >
      {tone === "success" ? <CircleCheck className="size-3" aria-hidden /> : null}
      {label}
    </span>
  );
}
