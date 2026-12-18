// Route handlers under /api/auth/*. Each app re-exports the ones it offers:
//   customer-web, merchant-portal: otp/request, otp/verify, google, refresh, logout, session
//   admin:                         login (email + password), refresh, logout, session
// Tokens never reach browser JavaScript: they go into httpOnly cookies here.
import "server-only";

import { type NextRequest, NextResponse } from "next/server";

import { ApiError, errorEnvelope, toApiError, WebErrorCode } from "../errors";
import {
  type AuthAppConfig,
  type AuthUser,
  cookieNames,
  type TokenPair,
} from "./config";
import { isExpired, readAccessClaims } from "./tokens";
import {
  asApiError,
  callBackend,
  clearSessionCookies,
  isOk,
  isSameOrigin,
  refreshTokens,
  revokeTokens,
  setSessionCookies,
} from "./session";

/** Body of a successful sign-in or refresh. */
export interface SessionUserResponse {
  user: AuthUser;
  is_new_user?: boolean;
}

/** Body of GET /api/auth/session. */
export interface SessionResponse {
  user_id: string;
  role: AuthUser["role"];
  /** Access token expiry, seconds since the epoch. */
  expires_at: number;
}

type Handler = (request: NextRequest) => Promise<Response>;

function errorResponse(error: ApiError): NextResponse {
  // A failure with no HTTP answer (network, timeout) is a bad gateway for the browser.
  const status = error.status || (error.code === WebErrorCode.TIMEOUT ? 504 : 502);
  return NextResponse.json(error.toEnvelope(), { status });
}

function crossOrigin(): NextResponse {
  return NextResponse.json(
    errorEnvelope(WebErrorCode.CROSS_ORIGIN, "Cross-origin request refused."),
    { status: 403 },
  );
}

async function readJson(request: NextRequest): Promise<Record<string, unknown>> {
  try {
    const body: unknown = await request.json();
    return typeof body === "object" && body !== null ? (body as Record<string, unknown>) : {};
  } catch {
    return {};
  }
}

/** Only these fields reach the API; the rest (e.g. a `role_hint`) is dropped. */
function pick(body: Record<string, unknown>, fields: readonly string[]): Record<string, unknown> {
  return Object.fromEntries(fields.filter((f) => f in body).map((f) => [f, body[f]]));
}

/** Guard + error envelope around every state-changing handler. */
function post(handler: Handler): Handler {
  return async (request) => {
    if (!isSameOrigin(request)) return crossOrigin();
    try {
      return await handler(request);
    } catch (error) {
      return errorResponse(toApiError(error));
    }
  };
}

export function createAuthHandlers(config: AuthAppConfig) {
  const names = cookieNames(config);

  /** Sign in at `path`; keep the session only if this app serves the role. */
  function signIn(path: string, fields: readonly string[], extra: Record<string, unknown> = {}) {
    return post(async (request) => {
      const body = { ...pick(await readJson(request), fields), ...extra };
      const result = await callBackend(config, path, { body });
      if (!isOk(result)) return errorResponse(asApiError(result));

      const pair = result.body as TokenPair & { is_new_user?: boolean };
      if (!config.allowedRoles.includes(pair.user.role)) {
        await revokeTokens(config, {
          accessToken: pair.access_token,
          refreshToken: pair.refresh_token,
        });
        const response = NextResponse.json(
          errorEnvelope(WebErrorCode.ROLE_NOT_ALLOWED, "This account cannot use this app.", {
            requestId: result.requestId,
          }),
          { status: 403 },
        );
        clearSessionCookies(response.cookies, config);
        return response;
      }

      const payload: SessionUserResponse = { user: pair.user };
      if (pair.is_new_user !== undefined) payload.is_new_user = pair.is_new_user;
      const response = NextResponse.json(payload);
      setSessionCookies(response.cookies, config, pair);
      return response;
    });
  }

  const roleHint = config.roleHint ? { role_hint: config.roleHint } : {};

  return {
    /** POST {phone}: sends the SMS code. No cookies involved. */
    otpRequest: post(async (request) => {
      const body = { ...pick(await readJson(request), ["phone"]), purpose: "login" };
      const language = request.headers.get("accept-language");
      const result = await callBackend(config, "/auth/otp/request", {
        body,
        headers: language ? { "accept-language": language } : {},
      });
      if (!isOk(result)) return errorResponse(asApiError(result));
      return NextResponse.json(result.body);
    }),

    /** POST {phone, code}. */
    otpVerify: signIn("/auth/otp/verify", ["phone", "code"], roleHint),

    /** POST {id_token} from Google Identity Services. */
    google: signIn("/auth/google", ["id_token"], roleHint),

    /** POST {email, password}: admin app only. */
    adminLogin: signIn("/auth/admin/login", ["email", "password"]),

    /** POST: rotate the refresh cookie (the browser fetch wrapper calls this on a 401). */
    refresh: post(async (request) => {
      const refreshToken = request.cookies.get(names.refresh)?.value;
      if (!refreshToken) {
        const response = errorResponse(
          new ApiError({ status: 401, code: "UNAUTHORIZED", message: "Not signed in." }),
        );
        clearSessionCookies(response.cookies, config);
        return response;
      }
      const result = await refreshTokens(config, refreshToken);
      if (!result.ok) {
        const response = errorResponse(result.error);
        // Keep the cookies when the API was merely unreachable; drop them when it said no.
        if (result.error.status !== 0) clearSessionCookies(response.cookies, config);
        return response;
      }
      if (!config.allowedRoles.includes(result.pair.user.role)) {
        const response = NextResponse.json(
          errorEnvelope(WebErrorCode.ROLE_NOT_ALLOWED, "This account cannot use this app."),
          { status: 403 },
        );
        clearSessionCookies(response.cookies, config);
        return response;
      }
      const payload: SessionUserResponse = { user: result.pair.user };
      const response = NextResponse.json(payload);
      setSessionCookies(response.cookies, config, result.pair);
      return response;
    }),

    /** POST: revoke the refresh token on the API and clear both cookies. Always 204. */
    logout: post(async (request) => {
      let accessToken = request.cookies.get(names.access)?.value;
      let refreshToken = request.cookies.get(names.refresh)?.value;
      if (refreshToken) {
        const claims = accessToken ? readAccessClaims(accessToken) : null;
        // The API's logout needs a live access token: get one first if it has expired.
        if (!accessToken || !claims || isExpired(claims, Date.now() / 1000)) {
          const refreshed = await refreshTokens(config, refreshToken);
          if (refreshed.ok) {
            accessToken = refreshed.pair.access_token;
            refreshToken = refreshed.pair.refresh_token;
          } else {
            accessToken = undefined;
          }
        }
        if (accessToken) await revokeTokens(config, { accessToken, refreshToken });
      }
      const response = new NextResponse(null, { status: 204 });
      clearSessionCookies(response.cookies, config);
      return response;
    }),

    /** GET: who is signed in, read from the access cookie; 401 if nobody. */
    session: (request: NextRequest): Response => {
      const token = request.cookies.get(names.access)?.value;
      const claims = token ? readAccessClaims(token) : null;
      if (!claims || isExpired(claims) || !config.allowedRoles.includes(claims.role)) {
        return NextResponse.json(errorEnvelope("UNAUTHORIZED", "Not signed in."), {
          status: 401,
        });
      }
      const payload: SessionResponse = {
        user_id: claims.userId,
        role: claims.role,
        expires_at: claims.exp,
      };
      return NextResponse.json(payload, { headers: { "cache-control": "no-store" } });
    },
  };
}
