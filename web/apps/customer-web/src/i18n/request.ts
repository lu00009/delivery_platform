import { LOCALE_COOKIE, LOCALES, mergeMessages, resolveLocale } from "@adamago/ui/lib/locale";
import { cookies, headers } from "next/headers";
import { getRequestConfig } from "next-intl/server";

// Shared messages (packages/ui) and this app's own, per locale.
const MESSAGES = {
  en: () => Promise.all([import("@adamago/ui/messages/en.json"), import("../../messages/en.json")]),
  am: () => Promise.all([import("@adamago/ui/messages/am.json"), import("../../messages/am.json")]),
  om: () => Promise.all([import("@adamago/ui/messages/om.json"), import("../../messages/om.json")]),
} as const;

// No locale in the URL: the cookie set by the language switcher, else Accept-Language.
export default getRequestConfig(async () => {
  const locale = resolveLocale(
    (await cookies()).get(LOCALE_COOKIE)?.value,
    (await headers()).get("accept-language"),
    LOCALES,
  );
  const [base, app] = await MESSAGES[locale]();
  return {
    locale,
    timeZone: "Africa/Addis_Ababa",
    messages: mergeMessages(base.default, app.default),
  };
});
