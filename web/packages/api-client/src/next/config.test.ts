import { describe, expect, it } from "vitest";

import { type AuthAppConfig, isPublicPath, safeNextPath } from "./config";

const config: AuthAppConfig = {
  cookiePrefix: "t",
  allowedRoles: ["customer"],
  apiBaseUrl: "http://api.test",
  loginPath: "/login",
  homePath: "/",
  publicPaths: ["/", "/login", "/shops/*"],
};

describe("safeNextPath", () => {
  it.each(["/account", "/orders/1?x=2", "/"])("keeps the same-site path %s", (path) => {
    expect(safeNextPath(path, "/home")).toBe(path);
  });

  it.each([null, undefined, "", "account", "//evil.example", "/\\evil.example", "https://evil.example", "javascript:alert(1)"])(
    "falls back for %s",
    (path) => {
      expect(safeNextPath(path, "/home")).toBe("/home");
    },
  );
});

describe("isPublicPath", () => {
  it("matches exact entries only", () => {
    expect(isPublicPath(config, "/")).toBe(true);
    expect(isPublicPath(config, "/login")).toBe(true);
    expect(isPublicPath(config, "/login/x")).toBe(false);
    expect(isPublicPath(config, "/account")).toBe(false);
  });

  it("matches a /* entry and everything below it, not a sibling prefix", () => {
    expect(isPublicPath(config, "/shops")).toBe(true);
    expect(isPublicPath(config, "/shops/42")).toBe(true);
    expect(isPublicPath(config, "/shopsx")).toBe(false);
  });
});
