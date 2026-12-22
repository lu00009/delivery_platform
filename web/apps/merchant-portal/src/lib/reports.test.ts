import { describe, expect, it } from "vitest";

import { type EarningsDay, monthlyTotals, niceTicks } from "./reports";

const day = (date: string, gross: number): EarningsDay => ({
  date,
  order_count: 1,
  gross_santim: gross,
  commission_santim: gross / 10,
  refunds_santim: 0,
  adjustments_santim: 0,
  net_santim: gross - gross / 10,
  payouts_santim: 0,
  parcel_count: 0,
  parcel_santim: 0,
  cancellation_fee_santim: 0,
});

describe("monthlyTotals", () => {
  it("sums days per month", () => {
    expect(monthlyTotals([day("2026-11-30", 1000), day("2026-12-01", 2000), day("2026-12-02", 3000)])).toEqual([
      expect.objectContaining({ month: "2026-11", order_count: 1, gross_santim: 1000, net_santim: 900 }),
      expect.objectContaining({ month: "2026-12", order_count: 2, gross_santim: 5000, commission_santim: 500 }),
    ]);
  });
});

describe("niceTicks", () => {
  it.each([
    [0, [0]],
    [95, [0, 50, 100]],
    [1234, [0, 500, 1000, 1500]],
  ])("ticks for %i", (max, ticks) => {
    expect(niceTicks(max)).toEqual(ticks);
  });
});
