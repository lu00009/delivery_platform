import { describe, expect, it } from "vitest";

import { LOCALES, mergeMessages, resolveLocale } from "./locale";

describe("resolveLocale", () => {
  it("prefers a supported cookie", () => {
    expect(resolveLocale("om", "am,en;q=0.5", LOCALES)).toBe("om");
  });

  it("ignores an unsupported cookie and ranks Accept-Language by quality", () => {
    expect(resolveLocale("fr", "fr-FR,en;q=0.4,am-ET;q=0.8", LOCALES)).toBe("am");
  });

  it("falls back to the first locale", () => {
    expect(resolveLocale(undefined, null, LOCALES)).toBe("en");
    expect(resolveLocale(undefined, "de,fr;q=0.9", LOCALES)).toBe("en");
    expect(resolveLocale(undefined, "am;q=0", LOCALES)).toBe("en");
  });
});

describe("mergeMessages", () => {
  it("overlays namespace by namespace, keeping the shared keys", () => {
    expect(mergeMessages({ common: { a: "1", b: "2" }, errors: { x: "x" } }, { common: { b: "B" }, app: { t: "t" } })).toEqual({
      common: { a: "1", b: "B" },
      errors: { x: "x" },
      app: { t: "t" },
    });
  });
});
