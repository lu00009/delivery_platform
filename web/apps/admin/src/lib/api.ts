"use client";

import { createBrowserApi } from "@adamago/api-client/next/browser";

import { LOGIN_PATH } from "./auth-paths";

/** The typed API client for client components (through /api/backend, cookies ride along). */
export const api = createBrowserApi({ loginPath: LOGIN_PATH });
