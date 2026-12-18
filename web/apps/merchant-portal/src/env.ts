import "server-only";

import { appEnvSchema, loadEnv } from "@adamago/config/next/env";

/** Validated server environment (see .env.example). */
export const env = loadEnv(appEnvSchema({ google: true, uploads: true }));
