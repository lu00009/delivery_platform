import { describe, expect, it } from "vitest";

import { checkWithdrawal } from "./withdrawal";

const rules = { available_santim: 50_000, min_withdrawal_santim: 10_000, withdrawal_fee_santim: 500 };

describe("checkWithdrawal", () => {
  it("takes the fee out of the amount", () => {
    expect(checkWithdrawal("100", rules)).toEqual({ santim: 10_000, receive: 9_500 });
    expect(checkWithdrawal("500.00", rules)).toEqual({ santim: 50_000, receive: 49_500 });
  });

  it("says why an amount is refused", () => {
    expect(checkWithdrawal("", rules)).toEqual({ error: "invalid" });
    expect(checkWithdrawal("99.99", rules)).toEqual({ error: "belowMinimum" });
    expect(checkWithdrawal("500.01", rules)).toEqual({ error: "tooMuch" });
  });
});
