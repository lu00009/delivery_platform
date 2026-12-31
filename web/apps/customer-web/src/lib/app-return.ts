// The customer app of each API environment (APP_ID_SUFFIX in
// mobile/apps/customer/config). Its Android manifest takes this link.
const APP_IDS: ReadonlyMap<string, string> = new Map([
  ["dev", "com.adamago.customer.dev"],
  ["staging", "com.adamago.customer.staging"],
  ["prod", "com.adamago.customer"],
]);

/** The link that brings the app back to the front; null for an unknown environment. */
export function appReturnLink(env: string): string | null {
  const id = APP_IDS.get(env);
  return id ? `${id}://payment-return` : null;
}
