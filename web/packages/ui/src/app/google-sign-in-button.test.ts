import { expect, test } from "vitest";

import { googleScriptUrl } from "./google-sign-in-button";

test("Google's script gets the page's language, English where Google has none", () => {
  expect(googleScriptUrl("am")).toBe("https://accounts.google.com/gsi/client?hl=am");
  expect(googleScriptUrl("en")).toBe("https://accounts.google.com/gsi/client?hl=en");
  expect(googleScriptUrl("om")).toBe("https://accounts.google.com/gsi/client?hl=en");
});
