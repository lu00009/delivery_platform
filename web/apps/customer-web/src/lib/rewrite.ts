// Where proxy.ts sends a page request internally. Pages live under
// app/[locale]/ so that public ones can be rendered once per locale and
// cached (ISR): they must not read cookies themselves. The visible URL never
// has the locale; it comes from the NEXT_LOCALE cookie or Accept-Language.
import { LOCALES, type Locale, resolveLocale } from "@adamago/ui/lib/locale";

import { locationCell, parseLocation } from "./location";

/** Internal path of the home page: one cached page per location cell. */
export const HOME_SEGMENT = "home";

export function internalPath(
  pathname: string,
  { locale, location }: { locale: Locale; location: string | undefined },
): string {
  if (pathname === "/") {
    return `/${locale}/${HOME_SEGMENT}/${locationCell(parseLocation(location))}`;
  }
  return `/${locale}${pathname}`;
}

export function requestLocale(cookie: string | undefined, acceptLanguage: string | null): Locale {
  return resolveLocale(cookie, acceptLanguage, LOCALES);
}
