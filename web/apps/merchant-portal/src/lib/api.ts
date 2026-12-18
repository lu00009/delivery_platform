"use client";

import { createBrowserApi } from "@adamago/api-client/next/browser";

/** The typed API client for client components (through /api/backend, cookies ride along). */
export const api = createBrowserApi({ loginPath: "/login" });

/** A fresh Idempotency-Key for one logical write (reuse it only to retry that write). */
export function idempotencyKey(): string {
  return crypto.randomUUID();
}
