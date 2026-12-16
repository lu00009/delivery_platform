import { describe, expect, it } from "vitest";

import { ApiError, toApiError, WebErrorCode } from "./errors";

describe("ApiError.fromResponse", () => {
  it("reads the error envelope", () => {
    const error = ApiError.fromResponse(
      429,
      { error: { code: "RATE_LIMITED", message: "Slow down", details: { retry_after: 30 }, request_id: "r1" } },
      "header-id",
    );
    expect(error).toMatchObject({ status: 429, code: "RATE_LIMITED", details: { retry_after: 30 }, requestId: "r1" });
  });

  it("tolerates an envelope without details", () => {
    const error = ApiError.fromResponse(400, { error: { code: "X", message: "m", request_id: null } }, "h");
    expect(error.details).toEqual({});
    expect(error.requestId).toBe("h");
  });

  it("maps anything else to UNKNOWN_ERROR", () => {
    expect(ApiError.fromResponse(502, "<html>Bad gateway</html>").code).toBe(WebErrorCode.UNKNOWN);
  });
});

describe("toApiError", () => {
  it("maps a fetch TypeError to NETWORK_ERROR", () => {
    expect(toApiError(new TypeError("fetch failed"))).toMatchObject({ status: 0, code: WebErrorCode.NETWORK });
  });

  it("maps a timeout to TIMEOUT", () => {
    expect(toApiError(new DOMException("t", "TimeoutError")).code).toBe(WebErrorCode.TIMEOUT);
  });

  it("returns an ApiError unchanged", () => {
    const error = new ApiError({ status: 404, code: "NOT_FOUND", message: "x" });
    expect(toApiError(error)).toBe(error);
  });
});
