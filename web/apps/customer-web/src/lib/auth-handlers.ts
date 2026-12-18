import "server-only";

import { createAuthHandlers } from "@adamago/api-client/next/route-handlers";

import { authConfig } from "./auth";

export const authHandlers = createAuthHandlers(authConfig);
