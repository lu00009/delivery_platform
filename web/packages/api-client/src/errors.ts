/** The backend's error envelope (AGENTS.md section 3). The web apps' own route
 * handlers answer with the same shape. */
export interface ErrorBody {
  code: string;
  message: string;
  details: Record<string, unknown>;
  request_id: string | null;
}

export interface ErrorEnvelope {
  error: ErrorBody;
}

/** Codes made on the web side, never sent by the backend. */
export const WebErrorCode = {
  /** The browser or the Next.js server could not reach the API. */
  NETWORK: "NETWORK_ERROR",
  /** No answer within the timeout. */
  TIMEOUT: "TIMEOUT",
  /** A response that is not the error envelope. */
  UNKNOWN: "UNKNOWN_ERROR",
  /** Signed in, but this app does not serve the account's role. */
  ROLE_NOT_ALLOWED: "ROLE_NOT_ALLOWED",
  /** A state-changing request from another origin (CSRF guard). */
  CROSS_ORIGIN: "CROSS_ORIGIN_REQUEST",
} as const;

export const REQUEST_ID_HEADER = "x-request-id";

export function isErrorEnvelope(value: unknown): value is ErrorEnvelope {
  if (typeof value !== "object" || value === null || !("error" in value)) return false;
  const body: unknown = value.error;
  return (
    typeof body === "object" &&
    body !== null &&
    "code" in body &&
    typeof body.code === "string" &&
    "message" in body &&
    typeof body.message === "string"
  );
}

export function errorEnvelope(
  code: string,
  message: string,
  options: { details?: Record<string, unknown>; requestId?: string | null } = {},
): ErrorEnvelope {
  return {
    error: {
      code,
      message,
      details: options.details ?? {},
      request_id: options.requestId ?? null,
    },
  };
}

/** A failed API call: an error envelope, or a web-side failure (`WebErrorCode`). */
export class ApiError extends Error {
  override readonly name = "ApiError";
  /** HTTP status; 0 when no response arrived. */
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;
  readonly requestId: string | null;

  constructor(init: {
    status: number;
    code: string;
    message: string;
    details?: Record<string, unknown>;
    requestId?: string | null;
    cause?: unknown;
  }) {
    super(init.message, { cause: init.cause });
    this.status = init.status;
    this.code = init.code;
    this.details = init.details ?? {};
    this.requestId = init.requestId ?? null;
  }

  /** From a response's status and parsed body (whatever it is). */
  static fromResponse(status: number, body: unknown, requestId?: string | null): ApiError {
    if (isErrorEnvelope(body)) {
      // The guard checks only code and message; details may be absent on the wire.
      const details: unknown = body.error.details;
      return new ApiError({
        status,
        code: body.error.code,
        message: body.error.message,
        details:
          typeof details === "object" && details !== null
            ? (details as Record<string, unknown>)
            : {},
        requestId: body.error.request_id ?? requestId ?? null,
      });
    }
    return new ApiError({
      status,
      code: WebErrorCode.UNKNOWN,
      message: `Unexpected response (HTTP ${status}).`,
      requestId: requestId ?? null,
    });
  }

  toEnvelope(): ErrorEnvelope {
    return errorEnvelope(this.code, this.message, {
      details: this.details,
      requestId: this.requestId,
    });
  }
}

/** Any thrown value as an `ApiError`, for catch blocks and query error handlers. */
export function toApiError(error: unknown): ApiError {
  if (error instanceof ApiError) return error;
  if (error instanceof DOMException && (error.name === "TimeoutError" || error.name === "AbortError")) {
    return new ApiError({
      status: 0,
      code: WebErrorCode.TIMEOUT,
      message: "The request timed out.",
      cause: error,
    });
  }
  // fetch() rejects with a TypeError when the network fails.
  if (error instanceof TypeError) {
    return new ApiError({
      status: 0,
      code: WebErrorCode.NETWORK,
      message: "The API could not be reached.",
      cause: error,
    });
  }
  return new ApiError({
    status: 0,
    code: WebErrorCode.UNKNOWN,
    message: "An unexpected error occurred.",
    cause: error,
  });
}
