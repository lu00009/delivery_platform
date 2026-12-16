import { NextRequest } from "next/server";

import type { ErrorEnvelope } from "../src/errors";
import type { AuthAppConfig, TokenPair } from "../src/next/config";

export const config: AuthAppConfig = {
  cookiePrefix: "t",
  allowedRoles: ["customer"],
  roleHint: "customer",
  apiBaseUrl: "http://api.test",
  loginPath: "/login",
  homePath: "/",
  publicPaths: ["/", "/login"],
};

export function jwt(payload: Record<string, unknown>): string {
  const encode = (value: unknown) => Buffer.from(JSON.stringify(value)).toString("base64url");
  return `${encode({ alg: "HS256" })}.${encode(payload)}.sig`;
}

const now = () => Math.floor(Date.now() / 1000);

export function pair(role: TokenPair["user"]["role"] = "customer", suffix = "1"): TokenPair {
  return {
    token_type: "bearer",
    access_token: jwt({ sub: "u1", role, exp: now() + 900, type: "access", n: suffix }),
    access_token_expires_in: 900,
    refresh_token: `refresh-${suffix}`,
    refresh_token_expires_in: 2_592_000,
    user: { id: "u1", phone: "+251900000000", phone_verified: true, role, status: "active", full_name: null },
  };
}

export function expiredAccess(): string {
  return jwt({ sub: "u1", role: "customer", exp: now() - 10, type: "access" });
}

export function request(
  path: string,
  init: { method?: string; cookies?: Record<string, string>; headers?: Record<string, string>; body?: unknown } = {},
): NextRequest {
  const headers = new Headers(init.headers);
  if (init.cookies) {
    headers.set("cookie", Object.entries(init.cookies).map(([k, v]) => `${k}=${v}`).join("; "));
  }
  if (init.body !== undefined) headers.set("content-type", "application/json");
  return new NextRequest(`http://app.test${path}`, {
    method: init.method ?? "GET",
    headers,
    body: init.body === undefined ? null : JSON.stringify(init.body),
  });
}

export function json(status: number, body: unknown): Response {
  return new Response(body === null ? null : JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json", "x-request-id": "req-1" },
  });
}

/** A fetch stub answering by "METHOD path" of the API; records every call. */
export function fakeApi(routes: Record<string, (body: unknown, headers: Headers) => Response>) {
  const calls: { method: string; url: URL; headers: Headers; body: unknown }[] = [];
  const fetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const req = new Request(input, init);
    const url = new URL(req.url);
    const text = await req.text();
    const body: unknown = text ? JSON.parse(text) : undefined;
    calls.push({ method: req.method, url, headers: req.headers, body });
    const route = routes[`${req.method} ${url.pathname}`];
    return route ? route(body, req.headers) : json(404, { error: { code: "NOT_FOUND", message: "nf", details: {}, request_id: null } });
  };
  return { fetch, calls };
}

/** The `error.code` of an error-envelope response. */
export async function errorCode(response: Response): Promise<string> {
  return ((await response.json()) as ErrorEnvelope).error.code;
}
