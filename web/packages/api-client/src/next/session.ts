// Server-side session plumbing shared by the route handlers and the proxy.
// Runs in Node.js (route handlers, proxy.ts); never imported by browser code.
import type { NextRequest, NextResponse } from "next/server";

import { ApiError, REQUEST_ID_HEADER, toApiError } from "../errors";
import {
  API_PREFIX,
  type AuthAppConfig,
  BACKEND_TIMEOUT_MS,
  cookieNames,
  type TokenPair,
} from "./config";

type ResponseCookies = NextResponse["cookies"];

export interface BackendResult {
  status: number;
  body: unknown;
  requestId: string | null;
}

/** POST/GET a JSON body to the API. Network failures and timeouts throw `ApiError`. */
export async function callBackend(
  config: AuthAppConfig,
  path: string,
  init: { method?: string; body?: unknown; accessToken?: string; headers?: HeadersInit } = {},
): Promise<BackendResult> {
  const headers = new Headers(init.headers);
  headers.set("accept", "application/json");
  if (init.body !== undefined) headers.set("content-type", "application/json");
  if (init.accessToken) headers.set("authorization", `Bearer ${init.accessToken}`);

  let response: Response;
  try {
    response = await fetch(new URL(API_PREFIX + path, config.apiBaseUrl), {
      method: init.method ?? "POST",
      headers,
      body: init.body === undefined ? null : JSON.stringify(init.body),
      cache: "no-store",
      redirect: "manual",
      signal: AbortSignal.timeout(BACKEND_TIMEOUT_MS),
    });
  } catch (error) {
    throw toApiError(error);
  }
  const text = await response.text();
  let body: unknown = null;
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = text;
    }
  }
  return { status: response.status, body, requestId: response.headers.get(REQUEST_ID_HEADER) };
}

export function isOk(result: BackendResult): boolean {
  return result.status >= 200 && result.status < 300;
}

export function asApiError(result: BackendResult): ApiError {
  return ApiError.fromResponse(result.status, result.body, result.requestId);
}

/** Rotate the refresh token. Resolves to the new pair, or the API's error. */
export async function refreshTokens(
  config: AuthAppConfig,
  refreshToken: string,
): Promise<{ ok: true; pair: TokenPair } | { ok: false; error: ApiError }> {
  try {
    const result = await callBackend(config, "/auth/refresh", {
      body: { refresh_token: refreshToken },
    });
    if (!isOk(result)) return { ok: false, error: asApiError(result) };
    return { ok: true, pair: result.body as TokenPair };
  } catch (error) {
    return { ok: false, error: toApiError(error) };
  }
}

/** Revoke a pair on the API (best effort: the cookies are cleared regardless). */
export async function revokeTokens(
  config: AuthAppConfig,
  tokens: { accessToken: string; refreshToken: string },
): Promise<void> {
  try {
    await callBackend(config, "/auth/logout", {
      accessToken: tokens.accessToken,
      body: { refresh_token: tokens.refreshToken },
    });
  } catch {
    // The refresh token still expires on its own.
  }
}

const COOKIE_BASE = {
  httpOnly: true,
  secure: true,
  sameSite: "lax",
  path: "/",
} as const;

/** Both tokens as httpOnly, Secure, SameSite=Lax cookies (AGENTS.md section 6). */
export function setSessionCookies(
  cookies: ResponseCookies,
  config: AuthAppConfig,
  pair: TokenPair,
): void {
  const names = cookieNames(config);
  cookies.set(names.access, pair.access_token, {
    ...COOKIE_BASE,
    maxAge: pair.access_token_expires_in,
  });
  cookies.set(names.refresh, pair.refresh_token, {
    ...COOKIE_BASE,
    maxAge: pair.refresh_token_expires_in,
  });
}

export function clearSessionCookies(cookies: ResponseCookies, config: AuthAppConfig): void {
  const names = cookieNames(config);
  for (const name of [names.access, names.refresh]) {
    cookies.set(name, "", { ...COOKIE_BASE, maxAge: 0 });
  }
}

/**
 * Whether a state-changing request comes from this site's own pages. The
 * SameSite=Lax cookies already stop most cross-site posts; this also stops
 * them from a sibling subdomain (same site, different origin).
 */
export function isSameOrigin(request: NextRequest): boolean {
  const fetchSite = request.headers.get("sec-fetch-site");
  if (fetchSite !== null) return fetchSite === "same-origin";
  const origin = request.headers.get("origin");
  return origin !== null && origin === request.nextUrl.origin;
}
