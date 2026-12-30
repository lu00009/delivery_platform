import type { Schemas } from "@adamago/api-client";

import { formatHundredths, parseHundredths } from "./settings-fields";

type Values = Schemas["WithdrawalSettingsValues"];
export type WithdrawalField = keyof Values;
export type WithdrawalDraft = Record<WithdrawalField, string>;
export type WithdrawalErrors = Partial<Record<WithdrawalField, "invalid" | "range" | "perDay" | "feeTooHigh">>;

/** The form's order. Limits mirror the API's (platform_settings/schemas.py). */
export const WITHDRAWAL_FIELDS: WithdrawalField[] = [
  "min_withdrawal_santim",
  "max_withdrawals_per_day",
  "withdrawal_fee_santim",
];
const MAX_FEE_SANTIM = 100_000;
export const WITHDRAWAL_LIMITS = { minimumEtb: { min: 1, max: 10_000 }, perDay: { min: 1, max: 50 } } as const;
const WHOLE = /^\d{1,9}$/;

export function toWithdrawalDraft(values: Values): WithdrawalDraft {
  return {
    min_withdrawal_santim: formatHundredths(values.min_withdrawal_santim),
    max_withdrawals_per_day: String(values.max_withdrawals_per_day),
    withdrawal_fee_santim: formatHundredths(values.withdrawal_fee_santim),
  };
}

export function validateWithdrawals(draft: WithdrawalDraft): WithdrawalErrors {
  const errors: WithdrawalErrors = {};
  const minimum = parseHundredths(draft.min_withdrawal_santim);
  const fee = parseHundredths(draft.withdrawal_fee_santim);
  if (minimum === null) errors.min_withdrawal_santim = "invalid";
  else if (minimum < WITHDRAWAL_LIMITS.minimumEtb.min * 100 || minimum > WITHDRAWAL_LIMITS.minimumEtb.max * 100) errors.min_withdrawal_santim = "range";
  const perDay = draft.max_withdrawals_per_day.trim();
  if (!WHOLE.test(perDay) || Number(perDay) < 1 || Number(perDay) > WITHDRAWAL_LIMITS.perDay.max) {
    errors.max_withdrawals_per_day = "perDay";
  }
  if (fee === null) errors.withdrawal_fee_santim = "invalid";
  // Something must be left to send.
  else if (fee > MAX_FEE_SANTIM || (minimum !== null && fee >= minimum)) errors.withdrawal_fee_santim = "feeTooHigh";
  return errors;
}

/** The PUT body from a valid draft. */
export function withdrawalBody(draft: WithdrawalDraft): Values {
  return {
    min_withdrawal_santim: parseHundredths(draft.min_withdrawal_santim) ?? 0,
    max_withdrawals_per_day: Number(draft.max_withdrawals_per_day.trim()),
    withdrawal_fee_santim: parseHundredths(draft.withdrawal_fee_santim) ?? 0,
  };
}
