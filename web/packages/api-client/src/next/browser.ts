// Browser side. Client components never see a token: they call the app's own
// route handlers, and the httpOnly cookies ride along.
//
//   const api = createBrowserApi({ loginPath: "/login" });
//   const me = await unwrap(api.GET("/api/v1/me"));
//
// On a 401 the wrapper calls /api/auth/refresh once (shared by all calls that
// fail at the same moment) and retries the request once. If the refresh fails
// too, the session is over: `onSessionExpired` runs (default: go to the login page).
import { type ApiClient, createApiClient } from "../client";
import { ApiError, REQUEST_ID_HEADER, toApiError } from "../errors";
import { AUTH_ROUTE_PATH, BACKEND_ROUTE_PATH } from "./config";

let refreshing: Promise<boolean> | null = null;

/** Rotate the session cookies once; concurrent callers share one request. */
export function refreshSession(): Promise<boolean> {
  refreshing ??= fetch(`${AUTH_ROUTE_PATH}/refresh`, {
    method: "POST",
    credentials: "same-origin",
  })
    .then((response) => response.ok)
    .catch(() => false)
    .finally(() => {
      refreshing = null;
    });
  return refreshing;
}

export interface BrowserApiOptions {
  loginPath: string;
  /** Default: go to `loginPath?reason=expired&next=<current page>`. */
  onSessionExpired?: () => void;
}

function goToLogin(loginPath: string): void {
  const next = window.location.pathname + window.location.search;
  const params = new URLSearchParams({ reason: "expired", next });
  window.location.assign(`${loginPath}?${params.toString()}`);
}

/** `fetch` with the refresh-once-and-retry rule. */
export function createAuthFetch(options: BrowserApiOptions): (request: Request) => Promise<Response> {
  const expired =
    options.onSessionExpired ??
    (() => {
      goToLogin(options.loginPath);
    });
  return async (request) => {
    const retry = request.clone(); // a body can be read only once
    const response = await fetch(request);
    if (response.status !== 401) return response;
    if (!(await refreshSession())) {
      expired();
      return response;
    }
    return fetch(retry);
  };
}

/** The typed API client for client components (through /api/backend). */
export function createBrowserApi(options: BrowserApiOptions): ApiClient {
  return createApiClient({
    baseUrl: BACKEND_ROUTE_PATH,
    credentials: "same-origin",
    fetch: createAuthFetch(options),
  });
}

/**
 * POST JSON to one of this app's /api/auth/* route handlers (sign-in forms).
 * Resolves to the response body; throws `ApiError` on failure.
 */
export async function postAuth<T>(path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${AUTH_ROUTE_PATH}/${path}`, {
      method: "POST",
      credentials: "same-origin",
      headers: { "content-type": "application/json", accept: "application/json" },
      body: body === undefined ? null : JSON.stringify(body),
    });
  } catch (error) {
    throw toApiError(error);
  }
  const text = await response.text();
  let parsed: unknown = null;
  try {
    parsed = text ? JSON.parse(text) : null;
  } catch {
    parsed = text;
  }
  if (!response.ok) {
    throw ApiError.fromResponse(response.status, parsed, response.headers.get(REQUEST_ID_HEADER));
  }
  return parsed as T;
}
