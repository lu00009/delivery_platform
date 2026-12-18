import { describe, expect, it } from "vitest";

import { isExpired, readAccessClaims } from "./tokens";

function jwt(payload: unknown): string {
  const encode = (value: unknown) => Buffer.from(JSON.stringify(value)).toString("base64url");
  return `${encode({ alg: "HS256" })}.${encode(payload)}.signature`;
}

describe("readAccessClaims", () => {
  it("reads sub, role and exp", () => {
    expect(readAccessClaims(jwt({ sub: "u1", role: "admin", exp: 100, type: "access" }))).toEqual({
      userId: "u1",
      role: "admin",
      exp: 100,
    });
  });

  it("reads non-ASCII payloads (base64url, UTF-8)", () => {
    const claims = readAccessClaims(jwt({ sub: "u1", role: "customer", exp: 1, name: "ሰላም" }));
    expect(claims?.role).toBe("customer");
  });

  it.each([
    ["not a jwt", "abc"],
    ["bad base64", "a.%%%.c"],
    ["no sub", jwt({ role: "admin", exp: 1 })],
    ["unknown role", jwt({ sub: "u", role: "superuser", exp: 1 })],
    ["exp not a number", jwt({ sub: "u", role: "admin", exp: "soon" })],
  ])("returns null for %s", (_label, token) => {
    expect(readAccessClaims(token)).toBeNull();
  });
});

describe("isExpired", () => {
  it("counts a token as expired 30 s early", () => {
    const claims = { userId: "u", role: "customer" as const, exp: 1000 };
    expect(isExpired(claims, 960)).toBe(false);
    expect(isExpired(claims, 970)).toBe(true);
  });
});
