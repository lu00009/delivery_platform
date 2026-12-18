import { type ApiError, WebErrorCode } from "./errors";

/**
 * Keys of the user-facing error messages, in the `errors` namespace of every
 * app's messages (packages/ui/messages/<locale>.json). Same wording as the
 * mobile apps (mobile/packages/core failure_messages.dart).
 *
 * The UI shows only these localized texts, never the server's English
 * `message`; the admin app may fall back to it for codes not listed here.
 */
export const ERROR_MESSAGE_KEYS = [
  "noConnection",
  "timeout",
  "serverUnavailable",
  "unknown",
  "sessionExpired",
  "forbidden",
  "notFound",
  "conflict",
  "validation",
  "rateLimited",
  "rateLimitedGeneric",
  "invalidPhone",
  "otpInvalid",
  "otpInvalidAttempts",
  "otpExpired",
  "otpAttemptsExceeded",
  "phoneRequired",
  "phoneInUse",
  "phoneAlreadyVerified",
  "accountSuspended",
  "googleAccountInUse",
  "googleSignInFailed",
  "invalidCredentials",
  "accountLocked",
  "wrongApp",
] as const;

export type ErrorMessageKey = (typeof ERROR_MESSAGE_KEYS)[number];

export interface ErrorMessage {
  key: ErrorMessageKey;
  /** ICU arguments for the message, e.g. `{ seconds: 30 }`. */
  values: Record<string, number>;
  /** Shown as "Reference: …" so support can find the request in the logs. */
  requestId: string | null;
  /** True when `key` comes only from the HTTP status, not from a known code. */
  fromStatus: boolean;
}

const BY_CODE: Partial<Record<string, ErrorMessageKey>> = {
  [WebErrorCode.NETWORK]: "noConnection",
  [WebErrorCode.TIMEOUT]: "timeout",
  [WebErrorCode.ROLE_NOT_ALLOWED]: "wrongApp",
  INVALID_PHONE: "invalidPhone",
  OTP_EXPIRED: "otpExpired",
  OTP_ATTEMPTS_EXCEEDED: "otpAttemptsExceeded",
  PHONE_REQUIRED: "phoneRequired",
  PHONE_IN_USE: "phoneInUse",
  PHONE_ALREADY_VERIFIED: "phoneAlreadyVerified",
  ACCOUNT_SUSPENDED: "accountSuspended",
  GOOGLE_ACCOUNT_IN_USE: "googleAccountInUse",
  GOOGLE_TOKEN_INVALID: "googleSignInFailed",
  INVALID_CREDENTIALS: "invalidCredentials",
  ACCOUNT_LOCKED: "accountLocked",
  ADMIN_OTP_LOGIN_NOT_ALLOWED: "wrongApp",
  ADMIN_GOOGLE_LOGIN_NOT_ALLOWED: "wrongApp",
  INVALID_REFRESH_TOKEN: "sessionExpired",
  REFRESH_TOKEN_EXPIRED: "sessionExpired",
  REFRESH_TOKEN_REUSED: "sessionExpired",
  TOKEN_EXPIRED: "sessionExpired",
  INVALID_TOKEN: "sessionExpired",
  EXTERNAL_SERVICE_ERROR: "serverUnavailable",
};

function intDetail(details: Record<string, unknown>, name: string): number | null {
  const value = details[name];
  return typeof value === "number" && Number.isFinite(value) ? Math.ceil(value) : null;
}

function byStatus(status: number): ErrorMessageKey {
  switch (status) {
    case 401:
      return "sessionExpired";
    case 403:
      return "forbidden";
    case 404:
      return "notFound";
    case 409:
      return "conflict";
    case 400:
    case 422:
      return "validation";
    case 429:
      return "rateLimitedGeneric";
    case 502:
    case 503:
    case 504:
      return "serverUnavailable";
    default:
      return "unknown";
  }
}

/** The message key and arguments to show for an error. */
export function describeApiError(error: ApiError): ErrorMessage {
  const base = { requestId: error.requestId, values: {}, fromStatus: false };

  if (error.code === "OTP_INVALID") {
    const left = intDetail(error.details, "attempts_remaining");
    return left === null
      ? { ...base, key: "otpInvalid" }
      : { ...base, key: "otpInvalidAttempts", values: { count: left } };
  }
  if (error.code === "RATE_LIMITED") {
    const wait = intDetail(error.details, "retry_after");
    return wait === null
      ? { ...base, key: "rateLimitedGeneric" }
      : { ...base, key: "rateLimited", values: { seconds: wait } };
  }
  const key = BY_CODE[error.code];
  if (key) return { ...base, key };
  return { ...base, key: byStatus(error.status), fromStatus: true };
}
