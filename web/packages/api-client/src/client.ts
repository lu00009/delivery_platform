import createClient, { type Client, type ClientOptions } from "openapi-fetch";

import { ApiError, REQUEST_ID_HEADER, toApiError } from "./errors";
import type { paths } from "./schema";

export type ApiClient = Client<paths>;

/** A typed client for the API. Paths are the schema's, e.g. "/api/v1/me". */
export function createApiClient(options: ClientOptions): ApiClient {
  return createClient<paths>(options);
}

// openapi-fetch types a success's `data` as optional: matching it with `data?: D`
// infers D as the response body itself, not `body | undefined`. (A 204 has no
// body: D is `never` there, and the call resolves to undefined.)
type FetchResult<D> =
  | { data?: D; error?: never; response: Response }
  | { data?: never; error?: unknown; response: Response };

/**
 * The data of an openapi-fetch call, or throw `ApiError` (error envelope,
 * network failure or timeout). For TanStack Query `queryFn`s and server code:
 *
 *   const me = await unwrap(api.GET("/api/v1/me"));
 */
export async function unwrap<D>(request: Promise<FetchResult<D>>): Promise<Exclude<D, undefined>> {
  let result: FetchResult<D>;
  try {
    result = await request;
  } catch (error) {
    throw toApiError(error);
  }
  const { response } = result;
  if (result.error !== undefined || !response.ok) {
    throw ApiError.fromResponse(
      response.status,
      result.error,
      response.headers.get(REQUEST_ID_HEADER),
    );
  }
  // Only the error branch lacks data (typed `never`, inferred as undefined).
  return result.data as Exclude<D, undefined>;
}
