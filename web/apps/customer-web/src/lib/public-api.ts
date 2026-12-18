// Server side, for the public pages: anonymous calls to the API that Next.js
// caches for REVALIDATE_SECONDS, so the pages can be regenerated in the
// background (ISR) instead of being rendered per request.
import "server-only";

import { type ApiClient, createApiClient } from "@adamago/api-client";
import { BACKEND_TIMEOUT_MS } from "@adamago/api-client/next/config";

import { env } from "@/env";

/** Keep in step with `export const revalidate` in the public pages (a literal there). */
export const REVALIDATE_SECONDS = 60;

export const publicApi: ApiClient = createApiClient({
  baseUrl: env.API_BASE_URL,
  fetch: (request: Request) =>
    fetch(request, {
      next: { revalidate: REVALIDATE_SECONDS },
      signal: AbortSignal.timeout(BACKEND_TIMEOUT_MS),
    }),
});
