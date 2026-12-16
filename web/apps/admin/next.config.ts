import { appEnvSchema, loadEnv } from "@adamago/config/next/env";
import { securityHeaders } from "@adamago/config/next/security-headers";
import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

// Fails the build (and `next dev`/`next start`) on a missing or invalid variable.
const env = loadEnv(appEnvSchema({ google: false }));

const config: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  transpilePackages: ["@adamago/ui", "@adamago/api-client"],
  headers() {
    return Promise.resolve([
      {
        source: "/:path*",
        headers: securityHeaders({
          apiOrigins: [env.API_PUBLIC_URL ?? env.API_BASE_URL],
          imageHosts: env.IMAGE_HOSTS,
          mapTileHosts: env.MAP_TILE_HOSTS,
          google: false,
          geolocation: false,
          dev: process.env.NODE_ENV === "development",
          // PDF preview of merchant and courier documents (presigned storage URLs).
          frameHosts: env.IMAGE_HOSTS,
        }),
      },
    ]);
  },
};

export default createNextIntlPlugin("./src/i18n/request.ts")(config);
