import { ApiError } from "@adamago/api-client";
import { describe, expect, it } from "vitest";

import type { OwnerMerchant } from "./merchant";
import { merchantStateOf } from "./merchant-state";

const cached = { id: "old-store", view: "owner", name: "Nafyad Grocery" } as OwnerMerchant;

function apiError(status: number, code: string, details: Record<string, unknown> = {}): ApiError {
  return new ApiError({ status, code, message: code, details });
}

describe("which store the portal shows", () => {
  it("shows the loaded store", () => {
    expect(merchantStateOf({ data: cached, isPending: false, error: null, chosen: null })).toEqual({
      kind: "ready",
      merchant: cached,
    });
  });

  it("sends an account without a store to registration, even with another account's store cached", () => {
    const error = apiError(404, "MERCHANT_NOT_FOUND");

    expect(merchantStateOf({ data: cached, isPending: false, error, chosen: null })).toEqual({ kind: "none" });
    expect(merchantStateOf({ data: undefined, isPending: false, error, chosen: null })).toEqual({ kind: "none" });
  });

  it("forgets a chosen store the account does not work for", () => {
    const error = apiError(404, "MERCHANT_NOT_FOUND");

    expect(merchantStateOf({ data: cached, isPending: false, error, chosen: "old-store" })).toBe("forget-choice");
  });

  it("asks staff of several stores to choose, over cached data", () => {
    const error = apiError(422, "MERCHANT_ID_REQUIRED", { merchant_ids: ["a", "b"] });

    expect(merchantStateOf({ data: cached, isPending: false, error, chosen: null })).toEqual({
      kind: "choose",
      merchantIds: ["a", "b"],
    });
  });

  it("keeps showing the loaded store when a refresh fails on the network or server", () => {
    for (const error of [apiError(0, "NETWORK_ERROR"), apiError(503, "SERVICE_UNAVAILABLE")]) {
      expect(merchantStateOf({ data: cached, isPending: false, error, chosen: null })).toEqual({
        kind: "ready",
        merchant: cached,
      });
    }
  });

  it("reports a first load that failed", () => {
    expect(merchantStateOf({ data: undefined, isPending: false, error: apiError(503, "X"), chosen: null })).toBe("error");
  });

  it("is loading before the first answer", () => {
    expect(merchantStateOf({ data: undefined, isPending: true, error: null, chosen: null })).toEqual({ kind: "loading" });
  });
});
