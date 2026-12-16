"use client";

import { toApiError } from "@adamago/api-client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { type ReactNode, useEffect, useState } from "react";

import { Toaster } from "../components/toaster";
import { type ApiErrorToastOptions, useApiErrorToast } from "../lib/use-api-error-toast";

declare module "@tanstack/react-query" {
  interface Register {
    /** `meta: { silent: true }` on a query or mutation that shows its own error. */
    queryMeta: { silent?: boolean };
    mutationMeta: { silent?: boolean };
  }
}

/** Retry network failures and 5xx twice; never a 4xx (it will fail the same way). */
function shouldRetry(failureCount: number, error: unknown): boolean {
  const { status } = toApiError(error);
  return failureCount < 2 && (status === 0 || status >= 500);
}

/**
 * TanStack Query and the toaster. Errors become toasts through the backend
 * error envelope (see useApiErrorToast):
 *   - every failed mutation, unless `meta.silent`;
 *   - a query only when it already had data (a background refresh failed):
 *     a first load shows the page's own error state instead.
 */
export function AppProviders({
  children,
  errors,
}: {
  children: ReactNode;
  errors?: ApiErrorToastOptions;
}) {
  const showError = useApiErrorToast(errors);
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: { staleTime: 30_000, retry: shouldRetry },
          mutations: { retry: false },
        },
      }),
  );

  // Final failures only: a query dispatches "error" after its last retry.
  useEffect(() => {
    const stopQueries = client.getQueryCache().subscribe((event) => {
      if (event.type !== "updated" || event.action.type !== "error") return;
      const { query } = event;
      if (query.meta?.silent || query.state.data === undefined) return;
      showError(event.action.error);
    });
    const stopMutations = client.getMutationCache().subscribe((event) => {
      if (event.type !== "updated" || event.action.type !== "error") return;
      if (event.mutation.meta?.silent) return;
      showError(event.action.error);
    });
    return () => {
      stopQueries();
      stopMutations();
    };
  }, [client, showError]);

  return (
    <QueryClientProvider client={client}>
      {children}
      <Toaster />
    </QueryClientProvider>
  );
}
