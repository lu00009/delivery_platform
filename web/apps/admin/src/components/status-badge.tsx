import { Badge, type Tone } from "@adamago/ui/components/badge";

const STATUS_TONES: Record<string, Tone> = {
  // Waiting for someone to act.
  submitted: "warning",
  pending: "warning",
  pending_payment: "warning",
  payment_confirmed: "warning",
  searching_courier: "warning",
  requested: "warning",
  manual_required: "warning",
  open: "warning",
  // Under way.
  offered: "info",
  initiated: "info",
  running: "info",
  in_progress: "info",
  accepted: "info",
  preparing: "info",
  ready_for_pickup: "info",
  courier_assigned: "info",
  courier_at_pickup: "info",
  picked_up: "info",
  on_the_way: "info",
  at_dropoff: "info",
  returning: "info",
  // Done, or in good standing.
  approved: "success",
  active: "success",
  verified: "success",
  delivered: "success",
  succeeded: "success",
  paid: "success",
  processed: "success",
  ready: "success",
  resolved: "success",
  // Went wrong.
  rejected: "error",
  suspended: "error",
  failed: "error",
  refused_at_pickup: "error",
  // Everything else (draft, cancelled, expired, refunded, …) is over or not started: neutral.
};

/** The label keeps the text color: the tint and the dot only help scanning. */
const TINTS: Record<Tone, string> = {
  neutral: "border-transparent bg-surface-2",
  info: "border-info/20 bg-info/10",
  success: "border-success/20 bg-success/10",
  warning: "border-warning/30 bg-warning/15",
  error: "border-error/20 bg-error/10",
};

export function statusTone(status: string): Tone {
  return STATUS_TONES[status] ?? "neutral";
}

/** A status badge; `label` is the human text, `status` picks the color. */
export function StatusBadge({ status, label }: { status: string; label: string }) {
  const tone = statusTone(status);
  return (
    <Badge tone={tone} className={TINTS[tone]}>
      {label}
    </Badge>
  );
}
