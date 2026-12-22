import type { Schemas } from "@adamago/api-client";

export type EarningsDay = Schemas["EarningsDayOut"];
export type Totals = Schemas["EarningsTotalsOut"];

export interface MonthTotals extends Totals {
  /** YYYY-MM */
  month: string;
}

const FIELDS = [
  "order_count",
  "gross_santim",
  "commission_santim",
  "refunds_santim",
  "adjustments_santim",
  "net_santim",
  "payouts_santim",
  "parcel_count",
  "parcel_santim",
  "cancellation_fee_santim",
] as const;

/** Daily earnings summed per calendar month (Adama days), oldest first. Integer santim only. */
export function monthlyTotals(days: EarningsDay[]): MonthTotals[] {
  const months = new Map<string, MonthTotals>();
  for (const day of days) {
    const month = day.date.slice(0, 7);
    let row = months.get(month);
    if (!row) {
      row = { month, order_count: 0, gross_santim: 0, commission_santim: 0, refunds_santim: 0, adjustments_santim: 0, net_santim: 0, payouts_santim: 0, parcel_count: 0, parcel_santim: 0, cancellation_fee_santim: 0 };
      months.set(month, row);
    }
    for (const field of FIELDS) row[field] += day[field];
  }
  return [...months.values()].sort((a, b) => a.month.localeCompare(b.month));
}

/** Round chart ticks: 0 and up to `count` steps of 1, 2 or 5 × 10^n covering `max`. */
export function niceTicks(max: number, count = 4): number[] {
  if (max <= 0) return [0];
  const raw = max / count;
  const magnitude = 10 ** Math.floor(Math.log10(raw));
  const step = ([1, 2, 5, 10].map((m) => m * magnitude).find((s) => s >= raw) ?? raw);
  const ticks: number[] = [];
  for (let value = 0; value < max + step; value += step) ticks.push(value);
  return ticks;
}
