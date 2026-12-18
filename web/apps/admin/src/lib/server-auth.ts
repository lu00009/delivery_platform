import "server-only";

import { createServerAuth } from "@adamago/api-client/next/server";

import { authConfig } from "./auth";

export const { getSession, requireSession, getApi } = createServerAuth(authConfig);
