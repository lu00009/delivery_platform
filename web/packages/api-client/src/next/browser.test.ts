import { afterEach, describe, expect, it, vi } from "vitest";

import { createAuthFetch } from "./browser";

afterEach(() => {
  vi.unstubAllGlobals();
});

function stubFetch(handler: (url: string, request: Request) => Response | Promise<Response>) {
  const calls: string[] = [];
  vi.stubGlobal("fetch", async (input: RequestInfo | URL, init?: RequestInit) => {
    const request =
      input instanceof Request ? input : new Request(new URL(String(input), "http://app.test"), init);
    const url = new URL(request.url).pathname;
    calls.push(`${request.method} ${url}`);
    return handler(url, request);
  });
  return calls;
}

describe("createAuthFetch", () => {
  it("refreshes once on a 401 and retries with the same body", async () => {
    let refreshed = false;
    const bodies: string[] = [];
    const calls = stubFetch(async (url, request) => {
      if (url === "/api/auth/refresh") {
        refreshed = true;
        return new Response(null, { status: 200 });
      }
      bodies.push(await request.text());
      return new Response(null, { status: refreshed ? 200 : 401 });
    });
    const authFetch = createAuthFetch({ loginPath: "/login", onSessionExpired: vi.fn() });

    const response = await authFetch(
      new Request("http://app.test/api/backend/api/v1/me/addresses", { method: "POST", body: '{"a":1}' }),
    );

    expect(response.status).toBe(200);
    expect(calls).toEqual([
      "POST /api/backend/api/v1/me/addresses",
      "POST /api/auth/refresh",
      "POST /api/backend/api/v1/me/addresses",
    ]);
    expect(bodies).toEqual(['{"a":1}', '{"a":1}']);
  });

  it("shares one refresh between calls that fail together", async () => {
    let refreshes = 0;
    let refreshed = false;
    stubFetch(async (url) => {
      if (url === "/api/auth/refresh") {
        refreshes += 1;
        await new Promise((resolve) => setTimeout(resolve, 10));
        refreshed = true;
        return new Response(null, { status: 200 });
      }
      return new Response(null, { status: refreshed ? 200 : 401 });
    });
    const authFetch = createAuthFetch({ loginPath: "/login", onSessionExpired: vi.fn() });

    const results = await Promise.all(
      [1, 2, 3].map((n) => authFetch(new Request(`http://app.test/api/backend/api/v1/x/${n}`))),
    );

    expect(results.map((r) => r.status)).toEqual([200, 200, 200]);
    expect(refreshes).toBe(1);
  });

  it("ends the session when the refresh fails, without a retry", async () => {
    const calls = stubFetch((url) => new Response(null, { status: url === "/api/auth/refresh" ? 401 : 401 }));
    const expired = vi.fn();
    const authFetch = createAuthFetch({ loginPath: "/login", onSessionExpired: expired });

    const response = await authFetch(new Request("http://app.test/api/backend/api/v1/me"));

    expect(response.status).toBe(401);
    expect(expired).toHaveBeenCalledOnce();
    expect(calls).toEqual(["GET /api/backend/api/v1/me", "POST /api/auth/refresh"]);
  });

  it("leaves other errors alone", async () => {
    const calls = stubFetch(() => new Response(null, { status: 403 }));
    const authFetch = createAuthFetch({ loginPath: "/login", onSessionExpired: vi.fn() });

    expect((await authFetch(new Request("http://app.test/api/backend/api/v1/me"))).status).toBe(403);
    expect(calls).toHaveLength(1);
  });
});
