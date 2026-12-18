"use client";

import { useSyncExternalStore } from "react";

// The payment the customer was just sent to pay, remembered across the trip to
// the provider. The return page polls the API for its status: it never reads
// the provider's query parameters. Not a secret (the status needs the session
// and is checked for ownership), so a plain cookie the page writes.

const COOKIE = "ag_cust_pay";
const MAX_AGE_SECONDS = 2 * 60 * 60;

export interface PendingPayment {
  paymentId: string;
  checkoutGroupId: string;
  orderIds: string[];
}

export function savePendingPayment(payment: PendingPayment): void {
  document.cookie = `${COOKIE}=${encodeURIComponent(JSON.stringify(payment))}; path=/; max-age=${MAX_AGE_SECONDS}; samesite=lax`;
}

export function readPendingPayment(): PendingPayment | null {
  const entry = document.cookie.split("; ").find((part) => part.startsWith(`${COOKIE}=`));
  if (!entry) return null;
  try {
    const value = JSON.parse(decodeURIComponent(entry.slice(COOKIE.length + 1))) as Partial<PendingPayment>;
    if (typeof value.paymentId !== "string" || typeof value.checkoutGroupId !== "string") return null;
    return {
      paymentId: value.paymentId,
      checkoutGroupId: value.checkoutGroupId,
      orderIds: Array.isArray(value.orderIds) ? value.orderIds.filter((id) => typeof id === "string") : [],
    };
  } catch {
    return null;
  }
}

let snapshot: { raw: string; value: PendingPayment | null } = { raw: "", value: null };

function readSnapshot(): PendingPayment | null {
  if (document.cookie !== snapshot.raw) snapshot = { raw: document.cookie, value: readPendingPayment() };
  return snapshot.value;
}

/** The remembered payment; `undefined` while rendering on the server. */
export function usePendingPayment(): PendingPayment | null | undefined {
  return useSyncExternalStore(
    () => () => undefined, // re-read on every render: only this page writes it
    readSnapshot,
    () => undefined,
  );
}
