"use client";

import { refreshSession } from "@adamago/api-client/next/browser";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback } from "react";

export interface ClientSession {
  user_id: string;
  role: string;
  expires_at: number;
}

export const SESSION_QUERY_KEY = ["session"] as const;

async function readSession(): Promise<Response> {
  return fetch("/api/auth/session", { credentials: "same-origin", cache: "no-store" });
}

/**
 * Who is signed in, from the app's own route handler (the token stays in its
 * httpOnly cookie). An expired access token is refreshed once first. Public
 * pages are cached for everyone, so they learn about the session here.
 */
async function fetchSession(): Promise<ClientSession | null> {
  let response = await readSession();
  if (response.status === 401 && (await refreshSession())) response = await readSession();
  if (response.status === 401) return null;
  if (!response.ok) throw new Error(`session ${String(response.status)}`);
  return (await response.json()) as ClientSession;
}

export function useSession() {
  return useQuery({
    queryKey: SESSION_QUERY_KEY,
    queryFn: fetchSession,
    staleTime: 15_000, // a local route handler: cheap; keeps the header right after signing out
    retry: false,
    meta: { silent: true },
  });
}

/** Call after signing in or out from a page that stays open (the sign-in dialog). */
export function useRefreshSession() {
  const client = useQueryClient();
  return useCallback(async () => {
    await client.invalidateQueries({ queryKey: SESSION_QUERY_KEY });
  }, [client]);
}
