import { createAuthProxy } from "@adamago/api-client/next/proxy";
import { LOCALE_COOKIE } from "@adamago/ui/lib/locale";
import { type NextRequest, NextResponse } from "next/server";

import { authConfig } from "@/lib/auth";
import { LOCATION_COOKIE } from "@/lib/location";
import { internalPath, requestLocale } from "@/lib/rewrite";

const authProxy = createAuthProxy(authConfig);

/**
 * The auth guard (session refresh, private pages), then an internal rewrite
 * to /<locale>/… (and the home page to its location cell): see lib/rewrite.ts.
 */
export async function proxy(request: NextRequest): Promise<NextResponse> {
  const guarded = await authProxy(request);
  // A redirect (to the login page) goes out as it is.
  if (guarded.headers.has("location")) return guarded;

  const url = request.nextUrl.clone();
  url.pathname = internalPath(request.nextUrl.pathname, {
    locale: requestLocale(request.cookies.get(LOCALE_COOKIE)?.value, request.headers.get("accept-language")),
    location: request.cookies.get(LOCATION_COOKIE)?.value,
  });
  // request.headers carries any cookies the guard just refreshed.
  const response = NextResponse.rewrite(url, { request: { headers: request.headers } });
  for (const cookie of guarded.cookies.getAll()) response.cookies.set(cookie);
  return response;
}

// Keep in step with PROXY_MATCHER in @adamago/api-client/next/proxy
// (Next.js reads this literal at build time; it cannot be imported).
export const config = {
  matcher: ["/((?!api/|_next/static|_next/image|favicon.ico|fonts/|.*\\.[a-zA-Z0-9]+$).*)"],
};
