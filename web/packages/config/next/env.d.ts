import type { z } from "zod";

declare const baseShape: {
  API_BASE_URL: z.ZodType<string>;
  API_PUBLIC_URL: z.ZodOptional<z.ZodType<string>>;
  IMAGE_HOSTS: z.ZodType<string[]>;
  MAP_TILE_HOSTS: z.ZodType<string[]>;
};
type BaseSchema = z.ZodObject<typeof baseShape>;
type GoogleShape = { GOOGLE_CLIENT_ID: z.ZodType<string> };
type SiteShape = { SITE_URL: z.ZodType<string> };
type UploadsShape = { UPLOAD_HOSTS: z.ZodType<string[]> };
type GoogleSchema = z.ZodObject<typeof baseShape & GoogleShape>;
type SiteGoogleSchema = z.ZodObject<typeof baseShape & SiteShape & GoogleShape>;
type GoogleUploadsSchema = z.ZodObject<typeof baseShape & GoogleShape & UploadsShape>;

export function appEnvSchema(options: { google: true; siteUrl: true; uploads?: false }): SiteGoogleSchema;
export function appEnvSchema(options: { google: true; siteUrl?: false; uploads: true }): GoogleUploadsSchema;
export function appEnvSchema(options: { google: true; siteUrl?: false; uploads?: false }): GoogleSchema;
export function appEnvSchema(options: { google: false; siteUrl?: false; uploads?: false }): BaseSchema;
export function loadEnv<S extends z.ZodType>(
  schema: S,
  source?: Record<string, string | undefined>,
): z.infer<S>;
