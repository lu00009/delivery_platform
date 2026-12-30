import type { Schemas } from "@adamago/api-client";

import { parseEtb } from "./money";

type Rules = Pick<
  Schemas["PayoutSummaryOut"],
  "available_santim" | "min_withdrawal_santim" | "withdrawal_fee_santim"
>;

/** The typed amount in santim and what arrives after the fee, or why it cannot be withdrawn. */
export function checkWithdrawal(
  text: string,
  rules: Rules,
): { santim: number; receive: number } | { error: "invalid" | "belowMinimum" | "tooMuch" } {
  const santim = parseEtb(text);
  if (santim === null) return { error: "invalid" };
  if (santim < rules.min_withdrawal_santim) return { error: "belowMinimum" };
  if (santim > rules.available_santim) return { error: "tooMuch" };
  return { santim, receive: santim - rules.withdrawal_fee_santim };
}
