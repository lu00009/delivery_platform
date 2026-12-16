import type { AuthAppConfig } from "@adamago/api-client/next/config";

import { env } from "@/env";

/** Merchant sign-in: phone code or Google; merchant owners and staff only. */
export const authConfig: AuthAppConfig = {
  cookiePrefix: "ag_merch",
  allowedRoles: ["merchant_owner", "merchant_staff"],
  roleHint: "merchant_owner",
  apiBaseUrl: env.API_BASE_URL,
  loginPath: "/login",
  homePath: "/",
  publicPaths: ["/login"],
};
