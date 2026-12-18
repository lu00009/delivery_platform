import type { components } from "../schema";

export type UserRole = components["schemas"]["UserRole"];
export type AuthUser = components["schemas"]["AuthUserOut"];
export type TokenPair = components["schemas"]["TokenPairOut"];
/** Roles a phone or Google sign-up may ask for (the backend's `role_hint`). */
export type RoleHint = components["schemas"]["GoogleLoginIn"]["role_hint"];

/** How one Next.js app signs users in. Built once per app in src/lib/auth.ts. */
export interface AuthAppConfig {
  /**
   * Prefix of the session cookie names. Must differ between the apps: on
   * localhost every port shares one cookie jar.
   */
  cookiePrefix: string;
  /** Roles this app serves; any other signed-in role is signed out again. */
  allowedRoles: readonly UserRole[];
  /** Role a new phone or Google account gets (not used by the admin app). */
  roleHint?: RoleHint;
  /** Backend origin as the Next.js server reaches it, e.g. http://localhost:8000. */
  apiBaseUrl: string;
  /** Sign-in page. */
  loginPath: string;
  /** Where to go after signing in when no `next` was given. */
  homePath: string;
  /**
   * Pages anyone may open. Everything else needs a session (deny by default).
   * An entry matches exactly; one ending in "/*" also matches everything below it.
   */
  publicPaths: readonly string[];
}

export const API_PREFIX = "/api/v1";
/** Route handlers that set and clear the session cookies. */
export const AUTH_ROUTE_PATH = "/api/auth";
/** Route handler that forwards browser calls to the API with the access token. */
export const BACKEND_ROUTE_PATH = "/api/backend";
/** Timeout of every call from the Next.js server to the API (AGENTS.md section 3). */
export const BACKEND_TIMEOUT_MS = 10_000;
/** Refresh this long before the access token expires, so it cannot expire mid-request. */
export const ACCESS_EXPIRY_SKEW_SECONDS = 30;

/** Why the user was sent to the sign-in page (`?reason=`). */
export type LoginReason = "expired" | "wrong-app";

export function cookieNames(config: AuthAppConfig): { access: string; refresh: string } {
  return { access: `${config.cookiePrefix}_at`, refresh: `${config.cookiePrefix}_rt` };
}

export function isPublicPath(config: AuthAppConfig, pathname: string): boolean {
  return config.publicPaths.some((entry) =>
    entry.endsWith("/*")
      ? pathname === entry.slice(0, -2) || pathname.startsWith(entry.slice(0, -1))
      : pathname === entry,
  );
}

/**
 * A same-site path to return to after signing in, or `fallback`. Rejects
 * anything that could leave the site ("//evil.example", "/\\evil", "https:…").
 */
export function safeNextPath(next: string | null | undefined, fallback: string): string {
  if (!next?.startsWith("/") || next.startsWith("//") || next.includes("\\")) return fallback;
  return next;
}
