import type { Locale } from "@adamago/ui/lib/locale";
import type base from "@adamago/ui/messages/en.json";

import type app from "../messages/en.json";

// Typed message keys for next-intl's t(); en.json is the reference locale.
declare module "next-intl" {
  interface AppConfig {
    Locale: Locale;
    Messages: typeof base & typeof app;
  }
}
