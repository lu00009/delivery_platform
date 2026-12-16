import type { z } from "zod";

declare const baseShape: {
  API_BASE_URL: z.ZodType<string>;
  API_PUBLIC_URL: z.ZodOptional<z.ZodType<string>>;
  IMAGE_HOSTS: z.ZodType<string[]>;
  MAP_TILE_HOSTS: z.ZodType<string[]>;
};
type BaseSchema = z.ZodObject<typeof baseShape>;
type GoogleSchema = z.ZodObject<typeof baseShape & { GOOGLE_CLIENT_ID: z.ZodType<string> }>;

export function appEnvSchema(options: { google: true }): GoogleSchema;
export function appEnvSchema(options: { google: false }): BaseSchema;
export function loadEnv<S extends z.ZodType>(
  schema: S,
  source?: Record<string, string | undefined>,
): z.infer<S>;
