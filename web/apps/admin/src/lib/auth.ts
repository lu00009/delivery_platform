import type { AuthAppConfig } from "@adamago/api-client/next/config";

import { env } from "@/env";

import { LOGIN_PATH } from "./auth-paths";

/** Admin sign-in: email + password only, admins only. */
export const authConfig: AuthAppConfig = {
  cookiePrefix: "ag_admin",
  allowedRoles: ["admin"],
  apiBaseUrl: env.API_BASE_URL,
  loginPath: LOGIN_PATH,
  homePath: "/",
  publicPaths: [LOGIN_PATH],
};
