import type base from "@adamago/ui/messages/en.json";

import type app from "../messages/en.json";

// Typed message keys for next-intl's t().
declare module "next-intl" {
  interface AppConfig {
    Locale: "en";
    Messages: typeof base & typeof app;
  }
}
