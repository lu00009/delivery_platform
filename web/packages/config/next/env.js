// Environment of the Next.js apps, validated with zod. next.config.ts calls
// loadEnv, so `next build` (and `next dev`/`next start`) fails at once, listing
// every missing or invalid variable. Values are read on the server only: no
// NEXT_PUBLIC_ variables, so one build runs in every environment (AGENTS.md 8).
import { z } from "zod";

/** An origin such as https://api.example.com (scheme + host + port, nothing else). */
const origin = z
  .url({ protocol: /^https?$/ })
  .transform((value) => new URL(value))
  .refine((url) => url.pathname === "/" && !url.search && !url.hash && !url.username, {
    message: "must be an origin only, e.g. https://api.example.com (no path)",
  })
  .transform((url) => url.origin);

/** Comma-separated origins, at least one. */
const originList = z
  .string()
  .transform((value) =>
    value
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean),
  )
  .pipe(z.array(origin).min(1, "needs at least one origin"));

/** @param {{ google: boolean; siteUrl?: boolean; uploads?: boolean }} options */
export function appEnvSchema({ google, siteUrl = false, uploads = false }) {
  const base = z.object({
    /** The API as the Next.js server reaches it (route handlers, server components). */
    API_BASE_URL: origin,
    /** The API as browsers reach it (CSP connect-src); defaults to API_BASE_URL. */
    API_PUBLIC_URL: origin.optional(),
    /** Hosts of product, merchant and document images (CSP img-src), e.g. the S3 public endpoint. */
    IMAGE_HOSTS: originList,
    /** Map tile hosts (CSP img-src and connect-src). */
    MAP_TILE_HOSTS: originList,
  });
  const site = siteUrl
    ? base.extend({
        /** Where people open this site, e.g. https://adamago.et: absolute links in OpenGraph tags. */
        SITE_URL: origin,
      })
    : base;
  const withUploads = uploads
    ? site.extend({
        /** Hosts browsers PUT presigned uploads to (CSP connect-src), e.g. the S3 endpoint. */
        UPLOAD_HOSTS: originList,
      })
    : site;
  return google
    ? withUploads.extend({
        /** OAuth web client ID for "Continue with Google"; must be in the API's GOOGLE_CLIENT_IDS. */
        GOOGLE_CLIENT_ID: z.string().regex(/^[\w.-]+\.apps\.googleusercontent\.com$/, {
          message: "must be a Google OAuth client ID (…apps.googleusercontent.com)",
        }),
      })
    : withUploads;
}

/**
 * Parse the environment or throw one error naming every bad variable.
 * @template {z.ZodType} S
 * @param {S} schema
 * @param {Record<string, string | undefined>} [source]
 * @returns {z.infer<S>}
 */
export function loadEnv(schema, source = process.env) {
  // Treat empty values as missing, as .env files often leave them blank.
  const cleaned = Object.fromEntries(
    Object.entries(source).filter(([, value]) => value !== undefined && value !== ""),
  );
  const result = schema.safeParse(cleaned);
  if (!result.success) {
    const lines = result.error.issues.map(
      (issue) => `  - ${issue.path.join(".") || "(root)"}: ${issue.message}`,
    );
    throw new Error(
      `Invalid environment variables (see this app's .env.example):\n${lines.join("\n")}`,
    );
  }
  return result.data;
}
