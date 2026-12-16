// The page guard each app runs from src/proxy.ts (Next.js 16 renamed the
// middleware.ts convention to proxy.ts; same mechanism).
//
// For every page request:
//   - a live access token with an allowed role: continue;
//   - an expired or missing access token with a refresh cookie: refresh now, put the
//     new tokens both on the response (browser) and on this request (so server
//     components render with them), then continue;
//   - a signed-in role this app does not serve: sign out, go to the login page;
//   - no session on a private page: go to the login page with ?next=<path>.
// Public pages never redirect; they only get the silent refresh.
// /api/* is not guarded here: its route handlers answer 401 as JSON instead.
import { type NextRequest, NextResponse } from "next/server";

import { type AuthAppConfig, cookieNames, isPublicPath, type LoginReason } from "./config";
import { clearSessionCookies, refreshTokens, setSessionCookies } from "./session";
import { isExpired, readAccessClaims } from "./tokens";

/**
 * Paths the proxy runs on: everything except /api, Next.js assets and static
 * files. Each app's src/proxy.ts must repeat this literal in its own `config`
 * (Next.js reads the matcher statically, so it cannot be imported).
 */
export const PROXY_MATCHER = "/((?!api/|_next/static|_next/image|favicon.ico|fonts/|.*\\.[a-zA-Z0-9]+$).*)";

export function createAuthProxy(config: AuthAppConfig) {
  const names = cookieNames(config);

  function toLogin(request: NextRequest, reason?: LoginReason): NextResponse {
    const url = new URL(config.loginPath, request.url);
    const { pathname, search } = request.nextUrl;
    if (pathname !== config.loginPath) url.searchParams.set("next", pathname + search);
    if (reason) url.searchParams.set("reason", reason);
    const response = NextResponse.redirect(url);
    clearSessionCookies(response.cookies, config);
    return response;
  }

  return async function proxy(request: NextRequest): Promise<NextResponse> {
    const isPublic = isPublicPath(config, request.nextUrl.pathname);
    const accessToken = request.cookies.get(names.access)?.value;
    const refreshToken = request.cookies.get(names.refresh)?.value;
    const claims = accessToken ? readAccessClaims(accessToken) : null;

    if (claims && !isExpired(claims)) {
      if (config.allowedRoles.includes(claims.role)) return NextResponse.next();
      return toLogin(request, "wrong-app");
    }

    if (refreshToken) {
      const result = await refreshTokens(config, refreshToken);
      if (result.ok) {
        const { pair } = result;
        if (!config.allowedRoles.includes(pair.user.role)) return toLogin(request, "wrong-app");
        // RequestCookies.set rewrites this request's Cookie header.
        request.cookies.set(names.access, pair.access_token);
        request.cookies.set(names.refresh, pair.refresh_token);
        const response = NextResponse.next({ request: { headers: request.headers } });
        setSessionCookies(response.cookies, config, pair);
        return response;
      }
      // API unreachable: keep the cookies and let the page show its error state.
      if (result.error.status === 0) return NextResponse.next();
      if (isPublic) {
        const response = NextResponse.next();
        clearSessionCookies(response.cookies, config);
        return response;
      }
      return toLogin(request, "expired");
    }

    return isPublic ? NextResponse.next() : toLogin(request);
  };
}
