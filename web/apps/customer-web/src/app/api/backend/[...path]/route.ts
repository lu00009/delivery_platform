import { createBackendRoute } from "@adamago/api-client/next/backend-route";

import { authConfig } from "@/lib/auth";

export const { GET, POST, PUT, PATCH, DELETE } = createBackendRoute(authConfig);
