import { afterEach, describe, expect, it, vi } from "vitest";

import { config, errorCode, fakeApi, json, pair, request } from "../../test/helpers";
import { createAuthHandlers } from "./route-handlers";

afterEach(() => {
  vi.unstubAllGlobals();
});

const sameOrigin = { "sec-fetch-site": "same-origin" };

function setCookies(response: Response): string[] {
  return response.headers.getSetCookie();
}

describe("sign-in handlers", () => {
  const handlers = createAuthHandlers(config);

  it("sets both tokens as httpOnly, Secure, SameSite=Lax cookies and returns only the user", async () => {
    const api = fakeApi({ "POST /api/v1/auth/otp/verify": () => json(200, { ...pair(), is_new_user: false }) });
    vi.stubGlobal("fetch", api.fetch);

    const response = await handlers.otpVerify(
      request("/api/auth/otp/verify", {
        method: "POST",
        headers: sameOrigin,
        body: { phone: "0900000000", code: "000000", role_hint: "courier" },
      }),
    );

    expect(response.status).toBe(200);
    const body: unknown = await response.json();
    expect(body).toEqual({ user: pair().user, is_new_user: false });
    expect(JSON.stringify(body)).not.toContain("refresh-1");
    // The app's role hint, not the one the browser sent.
    expect(api.calls[0]?.body).toEqual({ phone: "0900000000", code: "000000", role_hint: "customer" });
    const cookies = setCookies(response);
    expect(cookies).toHaveLength(2);
    for (const cookie of cookies) {
      expect(cookie).toMatch(/HttpOnly/i);
      expect(cookie).toMatch(/Secure/i);
      expect(cookie).toMatch(/SameSite=lax/i);
      expect(cookie).toMatch(/Path=\//);
    }
    expect(cookies.find((c) => c.startsWith("t_rt="))).toMatch(/Max-Age=2592000/);
  });

  it("posts Google's ID token to the API and keeps the session in cookies", async () => {
    const api = fakeApi({ "POST /api/v1/auth/google": () => json(200, { ...pair(), is_new_user: false }) });
    vi.stubGlobal("fetch", api.fetch);

    const response = await handlers.google(
      request("/api/auth/google", { method: "POST", headers: sameOrigin, body: { id_token: "google-token" } }),
    );

    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ user: pair().user, is_new_user: false });
    expect(api.calls[0]?.body).toEqual({ id_token: "google-token", role_hint: "customer" });
    expect(setCookies(response)).toHaveLength(2);
    expect(setCookies(response).every((c) => /HttpOnly/i.test(c))).toBe(true);
  });

  it("refuses a role this app does not serve, revokes the tokens and sets no session", async () => {
    const merchant = pair("merchant_owner");
    const api = fakeApi({
      "POST /api/v1/auth/google": () => json(200, { ...merchant, is_new_user: false }),
      "POST /api/v1/auth/logout": () => new Response(null, { status: 204 }),
    });
    vi.stubGlobal("fetch", api.fetch);

    const response = await handlers.google(
      request("/api/auth/google", { method: "POST", headers: sameOrigin, body: { id_token: "x" } }),
    );

    expect(response.status).toBe(403);
    expect(await errorCode(response)).toBe("ROLE_NOT_ALLOWED");
    const logout = api.calls.find((c) => c.url.pathname === "/api/v1/auth/logout");
    expect(logout?.headers.get("authorization")).toBe(`Bearer ${merchant.access_token}`);
    expect(logout?.body).toEqual({ refresh_token: merchant.refresh_token });
    expect(setCookies(response).every((c) => /Max-Age=0/.test(c))).toBe(true);
  });

  it("passes the API's error envelope and status through", async () => {
    const envelope = { error: { code: "OTP_INVALID", message: "m", details: { attempts_remaining: 2 }, request_id: "r" } };
    vi.stubGlobal("fetch", fakeApi({ "POST /api/v1/auth/otp/verify": () => json(401, envelope) }).fetch);

    const response = await handlers.otpVerify(
      request("/api/auth/otp/verify", { method: "POST", headers: sameOrigin, body: { phone: "1", code: "1" } }),
    );

    expect(response.status).toBe(401);
    expect(await response.json()).toEqual(envelope);
    expect(setCookies(response)).toHaveLength(0);
  });

  it("refuses a cross-origin sign-in (login CSRF)", async () => {
    const api = fakeApi({});
    vi.stubGlobal("fetch", api.fetch);
    const response = await handlers.adminLogin(
      request("/api/auth/login", { method: "POST", headers: { origin: "http://evil.test" }, body: {} }),
    );
    expect(response.status).toBe(403);
    expect(api.calls).toHaveLength(0);
  });
});

describe("refresh and logout", () => {
  const handlers = createAuthHandlers(config);

  it("rotates the cookies", async () => {
    const next = pair("customer", "2");
    vi.stubGlobal("fetch", fakeApi({ "POST /api/v1/auth/refresh": () => json(200, next) }).fetch);

    const response = await handlers.refresh(
      request("/api/auth/refresh", { method: "POST", headers: sameOrigin, cookies: { t_rt: "refresh-1" } }),
    );

    expect(response.status).toBe(200);
    expect(setCookies(response).some((c) => c.startsWith("t_rt=refresh-2"))).toBe(true);
  });

  it("clears the cookies when the API rejects the refresh token", async () => {
    const envelope = { error: { code: "REFRESH_TOKEN_REUSED", message: "m", details: {}, request_id: "r" } };
    vi.stubGlobal("fetch", fakeApi({ "POST /api/v1/auth/refresh": () => json(401, envelope) }).fetch);

    const response = await handlers.refresh(
      request("/api/auth/refresh", { method: "POST", headers: sameOrigin, cookies: { t_rt: "old" } }),
    );

    expect(response.status).toBe(401);
    expect(setCookies(response).every((c) => /Max-Age=0/.test(c))).toBe(true);
  });

  it("keeps the cookies when the API is unreachable", async () => {
    vi.stubGlobal("fetch", () => Promise.reject(new TypeError("fetch failed")));

    const response = await handlers.refresh(
      request("/api/auth/refresh", { method: "POST", headers: sameOrigin, cookies: { t_rt: "r" } }),
    );

    expect(response.status).toBe(502);
    expect(setCookies(response)).toHaveLength(0);
  });

  it("revokes the refresh token and clears both cookies on logout", async () => {
    const current = pair();
    const api = fakeApi({ "POST /api/v1/auth/logout": () => new Response(null, { status: 204 }) });
    vi.stubGlobal("fetch", api.fetch);

    const response = await handlers.logout(
      request("/api/auth/logout", {
        method: "POST",
        headers: sameOrigin,
        cookies: { t_at: current.access_token, t_rt: current.refresh_token },
      }),
    );

    expect(response.status).toBe(204);
    expect(api.calls[0]?.body).toEqual({ refresh_token: current.refresh_token });
    expect(setCookies(response).every((c) => /Max-Age=0/.test(c))).toBe(true);
  });
});
