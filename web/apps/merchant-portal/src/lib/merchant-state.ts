import { ApiError } from "@adamago/api-client";

import type { MerchantState, MyMerchant } from "./merchant";

function merchantIdsOf(error: unknown): string[] | null {
  if (!(error instanceof ApiError) || error.code !== "MERCHANT_ID_REQUIRED") return null;
  const ids = error.details.merchant_ids;
  return Array.isArray(ids) ? ids.map(String) : [];
}

/**
 * What to show for the GET /merchants/me query. The API's own answer about
 * which store this account has ("none", "choose") wins over data cached
 * earlier, which may be another account's store; only a network or server
 * failure keeps showing what was loaded.
 */
export function merchantStateOf({
  data,
  isPending,
  error,
  chosen,
}: {
  data: MyMerchant | undefined;
  isPending: boolean;
  error: unknown;
  chosen: string | null;
}): Exclude<MerchantState, { kind: "error" }> | "error" | "forget-choice" {
  const ids = merchantIdsOf(error);
  if (ids) return { kind: "choose", merchantIds: ids };
  if (error instanceof ApiError && error.code === "MERCHANT_NOT_FOUND") {
    return chosen ? "forget-choice" : { kind: "none" };
  }
  if (data) return { kind: "ready", merchant: data };
  if (isPending) return { kind: "loading" };
  return "error";
}
