import { ACCESS_EXPIRY_SKEW_SECONDS, type UserRole } from "./config";

/**
 * Claims read from the access token, for routing only (which pages to show,
 * when to refresh). The signature is not checked here: the web apps do not
 * hold the signing secret. The API checks the token on every call, so a forged
 * token gets nothing but a page shell.
 */
export interface AccessClaims {
  userId: string;
  role: UserRole;
  /** Expiry, seconds since the epoch. */
  exp: number;
}

const ROLES: readonly string[] = [
  "customer",
  "merchant_owner",
  "merchant_staff",
  "courier",
  "admin",
] satisfies readonly UserRole[];

function base64UrlDecode(segment: string): string {
  const base64 = segment.replace(/-/g, "+").replace(/_/g, "/");
  const padded = base64 + "=".repeat((4 - (base64.length % 4)) % 4);
  const bytes = Uint8Array.from(atob(padded), (c) => c.charCodeAt(0));
  return new TextDecoder().decode(bytes);
}

/** The claims of a JWT access token, or null if it is not one. */
export function readAccessClaims(token: string): AccessClaims | null {
  const payload = token.split(".")[1];
  if (!payload) return null;
  try {
    const claims: unknown = JSON.parse(base64UrlDecode(payload));
    if (typeof claims !== "object" || claims === null) return null;
    const { sub, role, exp } = claims as Record<string, unknown>;
    if (typeof sub !== "string" || typeof exp !== "number") return null;
    if (typeof role !== "string" || !ROLES.includes(role)) return null;
    return { userId: sub, role: role as UserRole, exp };
  } catch {
    return null;
  }
}

export function isExpired(claims: AccessClaims, nowSeconds = Date.now() / 1000): boolean {
  return claims.exp - ACCESS_EXPIRY_SKEW_SECONDS <= nowSeconds;
}
