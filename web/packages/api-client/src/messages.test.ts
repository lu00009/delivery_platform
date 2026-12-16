import { describe, expect, it } from "vitest";

import { ApiError, WebErrorCode } from "./errors";
import { describeApiError } from "./messages";

const error = (status: number, code: string, details: Record<string, unknown> = {}) =>
  new ApiError({ status, code, message: "server text", details, requestId: "req-1" });

describe("describeApiError", () => {
  it("uses a known code", () => {
    expect(describeApiError(error(403, "ACCOUNT_SUSPENDED"))).toMatchObject({
      key: "accountSuspended",
      requestId: "req-1",
      fromStatus: false,
    });
  });

  it("passes the remaining OTP attempts and the retry delay", () => {
    expect(describeApiError(error(401, "OTP_INVALID", { attempts_remaining: 3 }))).toMatchObject({
      key: "otpInvalidAttempts",
      values: { count: 3 },
    });
    expect(describeApiError(error(401, "OTP_INVALID")).key).toBe("otpInvalid");
    expect(describeApiError(error(429, "RATE_LIMITED", { retry_after: 12.2 }))).toMatchObject({
      key: "rateLimited",
      values: { seconds: 13 },
    });
  });

  it("falls back to the HTTP status for an unknown code", () => {
    expect(describeApiError(error(409, "ZONE_OVERLAP"))).toMatchObject({ key: "conflict", fromStatus: true });
    expect(describeApiError(error(503, "WHATEVER")).key).toBe("serverUnavailable");
    expect(describeApiError(error(418, "TEAPOT")).key).toBe("unknown");
  });

  it("maps web-side failures", () => {
    expect(describeApiError(error(0, WebErrorCode.NETWORK)).key).toBe("noConnection");
    expect(describeApiError(error(403, WebErrorCode.ROLE_NOT_ALLOWED)).key).toBe("wrongApp");
  });
});
