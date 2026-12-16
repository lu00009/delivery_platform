// Route handler for /api/backend/[...path]: forwards a browser call to the API
// with the access token from the httpOnly cookie. Browser code calls
// `/api/backend/api/v1/...` (the schema's own paths), so the generated types
// apply unchanged. A 401 goes back to the browser, whose fetch wrapper then
// refreshes once and retries (see ./browser.ts).
import "server-only";

import { type NextRequest, NextResponse } from "next/server";

import { errorEnvelope, toApiError, WebErrorCode } from "../errors";
import {
  API_PREFIX,
  type AuthAppConfig,
  BACKEND_ROUTE_PATH,
  BACKEND_TIMEOUT_MS,
  cookieNames,
} from "./config";
import { isSameOrigin } from "./session";

const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

/** Request headers passed on to the API; everything else (cookies included) is dropped. */
const FORWARD_REQUEST_HEADERS = [
  "accept",
  "accept-language",
  "content-type",
  "idempotency-key",
  "if-match",
  "if-none-match",
  "x-request-id",
];

/** Response headers passed back to the browser. */
const FORWARD_RESPONSE_HEADERS = [
  "cache-control",
  "content-disposition",
  "content-type",
  "etag",
  "retry-after",
  "x-request-id",
];

function copyHeaders(from: Headers, names: readonly string[]): Headers {
  const headers = new Headers();
  for (const name of names) {
    const value = from.get(name);
    if (value !== null) headers.set(name, value);
  }
  return headers;
}

function envelope(status: number, code: string, message: string): NextResponse {
  return NextResponse.json(errorEnvelope(code, message), { status });
}

export function createBackendRoute(config: AuthAppConfig) {
  const apiOrigin = new URL(config.apiBaseUrl).origin;
  const { access } = cookieNames(config);

  async function handler(request: NextRequest): Promise<Response> {
    const unsafe = !SAFE_METHODS.has(request.method);
    if (unsafe && !isSameOrigin(request)) {
      return envelope(403, WebErrorCode.CROSS_ORIGIN, "Cross-origin request refused.");
    }

    // The raw (still percent-encoded) path after /api/backend.
    const rest = request.nextUrl.pathname.slice(BACKEND_ROUTE_PATH.length);
    const target = new URL(rest + request.nextUrl.search, apiOrigin);
    // URL parsing resolves "..", "%2e%2e" included: only /api/v1/* on the API origin is allowed.
    if (target.origin !== apiOrigin || !target.pathname.startsWith(`${API_PREFIX}/`)) {
      return envelope(404, "NOT_FOUND", "Not found.");
    }

    const headers = copyHeaders(request.headers, FORWARD_REQUEST_HEADERS);
    const token = request.cookies.get(access)?.value;
    if (token) headers.set("authorization", `Bearer ${token}`);

    let upstream: Response;
    try {
      upstream = await fetch(target, {
        method: request.method,
        headers,
        body: unsafe ? await request.arrayBuffer() : null,
        cache: "no-store",
        redirect: "manual",
        signal: AbortSignal.timeout(BACKEND_TIMEOUT_MS),
      });
    } catch (error) {
      const apiError = toApiError(error);
      return NextResponse.json(apiError.toEnvelope(), {
        status: apiError.code === WebErrorCode.TIMEOUT ? 504 : 502,
      });
    }

    return new NextResponse(upstream.body, {
      status: upstream.status,
      headers: copyHeaders(upstream.headers, FORWARD_RESPONSE_HEADERS),
    });
  }

  return { GET: handler, POST: handler, PUT: handler, PATCH: handler, DELETE: handler };
}
