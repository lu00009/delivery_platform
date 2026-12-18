import { afterEach, describe, expect, it, vi } from "vitest";

import { config, errorCode, fakeApi, json, request } from "../../test/helpers";
import { createBackendRoute } from "./backend-route";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("createBackendRoute", () => {
  const route = createBackendRoute(config);

  it("forwards to the API with the access cookie as a bearer token, and nothing else", async () => {
    const api = fakeApi({ "POST /api/v1/me/addresses": () => json(201, { id: "a1" }) });
    vi.stubGlobal("fetch", api.fetch);

    const response = await route.POST(
      request("/api/backend/api/v1/me/addresses?x=1", {
        method: "POST",
        cookies: { t_at: "ACCESS", t_rt: "REFRESH", other: "1" },
        headers: { "sec-fetch-site": "same-origin", "idempotency-key": "k1", "x-forwarded-for": "1.2.3.4" },
        body: { label: "home" },
      }),
    );

    expect(response.status).toBe(201);
    expect(await response.json()).toEqual({ id: "a1" });
    const [call] = api.calls;
    expect(call?.url.href).toBe("http://api.test/api/v1/me/addresses?x=1");
    expect(call?.headers.get("authorization")).toBe("Bearer ACCESS");
    expect(call?.headers.get("idempotency-key")).toBe("k1");
    expect(call?.headers.get("cookie")).toBeNull();
    expect(call?.headers.get("x-forwarded-for")).toBeNull();
    expect(call?.body).toEqual({ label: "home" });
  });

  it("refuses a state-changing request from another origin", async () => {
    const api = fakeApi({});
    vi.stubGlobal("fetch", api.fetch);

    const response = await route.POST(
      request("/api/backend/api/v1/orders", { method: "POST", headers: { "sec-fetch-site": "cross-site" }, body: {} }),
    );

    expect(response.status).toBe(403);
    expect(await errorCode(response)).toBe("CROSS_ORIGIN_REQUEST");
    expect(api.calls).toHaveLength(0);
  });

  it.each(["/api/backend/health", "/api/backend/api/v1/%2e%2e/%2e%2e/docs", "/api/backend//evil.test/api/v1/x"])(
    "only reaches /api/v1 on the API origin: %s",
    async (path) => {
      const api = fakeApi({});
      vi.stubGlobal("fetch", api.fetch);
      const response = await route.GET(request(path));
      expect(response.status).toBe(404);
      expect(api.calls).toHaveLength(0);
    },
  );

  it("answers 502 with the envelope when the API is unreachable", async () => {
    vi.stubGlobal("fetch", () => Promise.reject(new TypeError("fetch failed")));
    const response = await route.GET(request("/api/backend/api/v1/me"));
    expect(response.status).toBe(502);
    expect(await errorCode(response)).toBe("NETWORK_ERROR");
  });
});
