import { LOCALES, type Locale, mergeMessages } from "@adamago/ui/lib/locale";
import * as rootParams from "next/root-params";
import { getRequestConfig } from "next-intl/server";

// Shared messages (packages/ui) and this app's own, per locale.
const MESSAGES = {
  en: () => Promise.all([import("@adamago/ui/messages/en.json"), import("../../messages/en.json")]),
  am: () => Promise.all([import("@adamago/ui/messages/am.json"), import("../../messages/am.json")]),
  om: () => Promise.all([import("@adamago/ui/messages/om.json"), import("../../messages/om.json")]),
} as const;

function isLocale(value: string | undefined): value is Locale {
  return (LOCALES as readonly (string | undefined)[]).includes(value);
}

// next/root-params is typed from the app's routes at build time
// (.next/types); until then the module is untyped.
const readLocaleParam = (rootParams as { locale: () => Promise<string | undefined> }).locale;

async function localeParam(): Promise<string | undefined> {
  try {
    return await readLocaleParam();
  } catch {
    return undefined; // outside app/[locale] (route handlers)
  }
}

// The locale is the [locale] root segment, which proxy.ts fills in from the
// NEXT_LOCALE cookie or Accept-Language: no cookie is read while rendering,
// so public pages can be static (ISR).
export default getRequestConfig(async () => {
  const requested = await localeParam();
  const locale = isLocale(requested) ? requested : "en";
  const [base, app] = await MESSAGES[locale]();
  return {
    locale,
    timeZone: "Africa/Addis_Ababa",
    messages: mergeMessages(base.default, app.default),
  };
});
