// Which store a staff member who works for several chose. Not a secret (an id);
// a plain cookie so it survives reloads. Tokens never live here.
export const STORE_COOKIE = "ag_merch_store";

export function readStoreCookie(): string | null {
  const match = document.cookie.split("; ").find((part) => part.startsWith(`${STORE_COOKIE}=`));
  return match ? decodeURIComponent(match.slice(STORE_COOKIE.length + 1)) : null;
}

export function writeStoreCookie(merchantId: string | null): void {
  const secure = window.location.protocol === "https:" ? "; Secure" : "";
  document.cookie = merchantId
    ? `${STORE_COOKIE}=${encodeURIComponent(merchantId)}; Path=/; Max-Age=31536000; SameSite=Lax${secure}`
    : `${STORE_COOKIE}=; Path=/; Max-Age=0; SameSite=Lax${secure}`;
}
