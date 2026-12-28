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

/** A status badge; `label` is the human text, `status` picks the dot's color. */
export function StatusBadge({ status, label }: { status: string; label: string }) {
  return <Badge tone={STATUS_TONES[status] ?? "neutral"}>{label}</Badge>;
}
