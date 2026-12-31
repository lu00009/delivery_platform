import type { AuthAppConfig } from "@adamago/api-client/next/config";

import { env } from "@/env";

/** Customer sign-in: phone code or Google; customers only. Browsing and the cart are public. */
export const authConfig: AuthAppConfig = {
  cookiePrefix: "ag_cust",
  allowedRoles: ["customer"],
  roleHint: "customer",
  apiBaseUrl: env.API_BASE_URL,
  loginPath: "/login",
  homePath: "/",
  publicPaths: ["/", "/login", "/search", "/cart", "/m/*", "/checkout/return/app/*"],
};
