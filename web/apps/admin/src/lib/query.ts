import type { ParamPatch } from "./url-state";

/** Query params for the API: drops empty values (openapi-fetch would send them as ""). */
export function compact<T extends ParamPatch>(params: T): { [K in keyof T]?: Exclude<T[K], null | ""> } {
  const result: Record<string, unknown> = {};
  for (const [name, value] of Object.entries(params)) {
    if (value !== null && value !== undefined && value !== "") result[name] = value;
  }
  return result as { [K in keyof T]?: Exclude<T[K], null | ""> };
}
