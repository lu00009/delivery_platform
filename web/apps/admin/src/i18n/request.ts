import { mergeMessages } from "@adamago/ui/lib/locale";
import base from "@adamago/ui/messages/en.json";
import { getRequestConfig } from "next-intl/server";

import app from "../../messages/en.json";

// English only for the MVP: no locale negotiation, no language switcher.
export default getRequestConfig(() =>
  Promise.resolve({
    locale: "en",
    timeZone: "Africa/Addis_Ababa",
    messages: mergeMessages(base, app),
  }),
);
