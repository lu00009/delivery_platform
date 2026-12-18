import { createAuthProxy } from "@adamago/api-client/next/proxy";

import { authConfig } from "@/lib/auth";

export const proxy = createAuthProxy(authConfig);

// Keep in step with PROXY_MATCHER in @adamago/api-client/next/proxy
// (Next.js reads this literal at build time; it cannot be imported).
export const config = {
  matcher: ["/((?!api/|_next/static|_next/image|favicon.ico|fonts/|.*\\.[a-zA-Z0-9]+$).*)"],
};
