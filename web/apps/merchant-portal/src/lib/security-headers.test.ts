import { securityHeaders } from "@adamago/config/next/security-headers";
import { expect, test } from "vitest";

function headers(google: boolean): Record<string, string> {
  const list = securityHeaders({
    apiOrigins: ["https://api.example.com"],
    imageHosts: [],
    mapTileHosts: [],
    google,
    geolocation: false,
    dev: false,
  });
  return Object.fromEntries(list.map((h) => [h.key, h.value]));
}

function directive(csp: string | undefined, name: string): string[] {
  const found = csp?.split("; ").find((d) => d.startsWith(`${name} `));
  return found?.split(" ").slice(1) ?? [];
}

// https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid#content_security_policy
test("the policy lets Google's sign-in button load, only where it is used", () => {
  const { "Content-Security-Policy": csp, "Cross-Origin-Opener-Policy": coop } = headers(true);
  expect(directive(csp, "script-src")).toContain("https://accounts.google.com/gsi/client");
  expect(directive(csp, "style-src")).toContain("https://accounts.google.com/gsi/style");
  expect(directive(csp, "connect-src")).toContain("https://accounts.google.com/gsi/");
  expect(directive(csp, "frame-src")).toEqual(["https://accounts.google.com/gsi/"]);
  expect(coop).toBe("same-origin-allow-popups");

  const without = headers(false);
  expect(without["Content-Security-Policy"]).not.toContain("google");
  expect(without["Cross-Origin-Opener-Policy"]).toBe("same-origin");
});
