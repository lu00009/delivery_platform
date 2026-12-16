import { afterEach, describe, expect, it, vi } from "vitest";

import { config, expiredAccess, fakeApi, json, pair, request } from "../../test/helpers";
import { createAuthProxy } from "./proxy";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("createAuthProxy", () => {
  const proxy = createAuthProxy(config);

  it("sends a visitor without a session to the login page with ?next", async () => {
    const response = await proxy(request("/account?tab=orders"));
    expect(response.status).toBe(307);
    expect(response.headers.get("location")).toBe("http://app.test/login?next=%2Faccount%3Ftab%3Dorders");
  });

  it("lets a visitor without a session open a public page", async () => {
    const response = await proxy(request("/"));
    expect(response.headers.get("location")).toBeNull();
    expect(response.headers.get("x-middleware-next")).toBe("1");
  });

  it("lets a live session with an allowed role through without calling the API", async () => {
    const api = fakeApi({});
    vi.stubGlobal("fetch", api.fetch);
    const response = await proxy(request("/account", { cookies: { t_at: pair().access_token } }));
    expect(response.headers.get("x-middleware-next")).toBe("1");
    expect(api.calls).toHaveLength(0);
  });

  it("signs out a role this app does not serve", async () => {
    const response = await proxy(request("/account", { cookies: { t_at: pair("courier").access_token } }));
    expect(response.headers.get("location")).toBe("http://app.test/login?next=%2Faccount&reason=wrong-app");
    expect(response.headers.getSetCookie().every((c) => /Max-Age=0/.test(c))).toBe(true);
  });

  it("refreshes an expired access token and hands the new one to the page render", async () => {
    const next = pair("customer", "2");
    vi.stubGlobal("fetch", fakeApi({ "POST /api/v1/auth/refresh": () => json(200, next) }).fetch);

    const response = await proxy(request("/account", { cookies: { t_at: expiredAccess(), t_rt: "refresh-1" } }));

    expect(response.headers.get("x-middleware-next")).toBe("1");
    expect(response.headers.getSetCookie().some((c) => c.startsWith("t_rt=refresh-2"))).toBe(true);
    // Server components of this request see the new cookies.
    expect(response.headers.get("x-middleware-request-cookie")).toContain("t_rt=refresh-2");
  });

  it("sends an ended session to the login page with reason=expired", async () => {
    const envelope = { error: { code: "REFRESH_TOKEN_EXPIRED", message: "m", details: {}, request_id: null } };
    vi.stubGlobal("fetch", fakeApi({ "POST /api/v1/auth/refresh": () => json(401, envelope) }).fetch);

    const response = await proxy(request("/account", { cookies: { t_rt: "old" } }));

    expect(response.headers.get("location")).toBe("http://app.test/login?next=%2Faccount&reason=expired");
  });
});
