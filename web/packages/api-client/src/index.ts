export type { components, operations, paths } from "./schema";
export type { ApiClient } from "./client";
export { createApiClient, unwrap } from "./client";
export type { ErrorBody, ErrorEnvelope } from "./errors";
export {
  ApiError,
  errorEnvelope,
  isErrorEnvelope,
  REQUEST_ID_HEADER,
  toApiError,
  WebErrorCode,
} from "./errors";
export type { ErrorMessage, ErrorMessageKey } from "./messages";
export { describeApiError, ERROR_MESSAGE_KEYS } from "./messages";

import type { components } from "./schema";

/** Shorthand for the API's named schemas: `Schemas["ProfileOut"]`. */
export type Schemas = components["schemas"];
