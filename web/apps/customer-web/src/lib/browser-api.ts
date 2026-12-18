"use client";

import { createBrowserApi } from "@adamago/api-client/next/browser";

/** Typed API client for client components (through /api/backend; cookies ride along). */
export const browserApi = createBrowserApi({ loginPath: "/login" });

/** A fresh Idempotency-Key (AGENTS.md section 3: money and order writes). */
export function newIdempotencyKey(): string {
  return crypto.randomUUID();
}
