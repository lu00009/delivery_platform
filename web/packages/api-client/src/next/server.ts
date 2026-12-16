// Server components and server actions: read the session cookies and call the
// API directly (server to server) with the access token. proxy.ts has already
// refreshed an expiring token before the page renders.
import "server-only";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { type ApiClient, createApiClient } from "../client";
import {
  type AuthAppConfig,
  BACKEND_TIMEOUT_MS,
  cookieNames,
  type LoginReason,
} from "./config";
import { type AccessClaims, readAccessClaims } from "./tokens";

export type Session = AccessClaims;

export function createServerAuth(config: AuthAppConfig) {
  const names = cookieNames(config);

  function loginUrl(reason?: LoginReason): string {
    return reason ? `${config.loginPath}?reason=${reason}` : config.loginPath;
  }

  async function accessToken(): Promise<string | undefined> {
    return (await cookies()).get(names.access)?.value;
  }

  /** The signed-in user (from the access cookie), or null. */
  async function getSession(): Promise<Session | null> {
    const token = await accessToken();
    const claims = token ? readAccessClaims(token) : null;
    if (!claims || claims.exp <= Date.now() / 1000) return null;
    return config.allowedRoles.includes(claims.role) ? claims : null;
  }

  /** The signed-in user; redirects to the login page if there is none. */
  async function requireSession(): Promise<Session> {
    const session = await getSession();
    if (!session) redirect(loginUrl());
    return session;
  }

  /**
   * A typed API client for this request, authenticated with the access cookie.
   * A 401 (session revoked meanwhile) redirects to the login page; other
   * errors are returned as usual (use `unwrap` to throw them as `ApiError`).
   */
  async function getApi(): Promise<ApiClient> {
    const token = await accessToken();
    return createApiClient({
      baseUrl: config.apiBaseUrl,
      fetch: async (request: Request) => {
        const headers = new Headers(request.headers);
        if (token) headers.set("authorization", `Bearer ${token}`);
        const response = await fetch(
          new Request(request, {
            headers,
            cache: "no-store",
            signal: AbortSignal.timeout(BACKEND_TIMEOUT_MS),
          }),
        );
        if (response.status === 401) redirect(loginUrl("expired"));
        return response;
      },
    });
  }

  return { getSession, requireSession, getApi };
}
