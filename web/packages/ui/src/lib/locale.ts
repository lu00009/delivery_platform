/** Languages of the customer and merchant apps (AGENTS.md section 1). */
export const LOCALES = ["en", "am", "om"] as const;
export type Locale = (typeof LOCALES)[number];
export const DEFAULT_LOCALE: Locale = "en";
/** next-intl's cookie name; set by the language switcher. */
export const LOCALE_COOKIE = "NEXT_LOCALE";
export const LOCALE_COOKIE_MAX_AGE = 60 * 60 * 24 * 365;

function isSupported<L extends string>(value: string, supported: readonly L[]): value is L {
  return (supported as readonly string[]).includes(value);
}

/**
 * The locale for a request: the cookie if it names a supported locale, else the
 * best `Accept-Language` match (by quality, language subtag only), else the first.
 */
export function resolveLocale<L extends string>(
  cookie: string | undefined,
  acceptLanguage: string | null,
  supported: readonly [L, ...L[]],
): L {
  if (cookie && isSupported(cookie, supported)) return cookie;
  const ranked = (acceptLanguage ?? "")
    .split(",")
    .map((part) => {
      const [tag = "", ...params] = part.trim().split(";");
      const q = params.find((p) => p.trim().startsWith("q="));
      return { lang: tag.split("-")[0]?.toLowerCase() ?? "", q: q ? Number(q.trim().slice(2)) : 1 };
    })
    .filter((entry) => entry.lang && Number.isFinite(entry.q) && entry.q > 0)
    .sort((a, b) => b.q - a.q);
  for (const { lang } of ranked) {
    if (isSupported(lang, supported)) return lang;
  }
  return supported[0];
}

type Messages = Record<string, Record<string, unknown>>;

/** Shared messages (this package) overlaid with an app's own, namespace by namespace. */
export function mergeMessages(base: Messages, app: Messages): Messages {
  const merged: Messages = { ...base };
  for (const [namespace, entries] of Object.entries(app)) {
    merged[namespace] = { ...merged[namespace], ...entries };
  }
  return merged;
}
