"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useMemo } from "react";

export type ParamPatch = Record<string, string | number | boolean | null | undefined>;

/**
 * Table state (page, sort, filters) lives in the URL, so a view can be
 * reloaded, shared and navigated back to. Empty values are removed; any
 * change other than `page` itself starts again from page 1.
 */
export function useUrlState() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const get = useCallback((name: string): string | undefined => searchParams.get(name) ?? undefined, [searchParams]);

  const set = useCallback(
    (patch: ParamPatch) => {
      const next = new URLSearchParams(searchParams.toString());
      for (const [name, value] of Object.entries(patch)) {
        if (value === null || value === undefined || value === "") next.delete(name);
        else next.set(name, String(value));
      }
      if (!("page" in patch)) next.delete("page");
      const query = next.toString();
      router.replace(query ? `${pathname}?${query}` : pathname, { scroll: false });
    },
    [router, pathname, searchParams],
  );

  const page = useMemo(() => {
    const parsed = Number.parseInt(searchParams.get("page") ?? "1", 10);
    return Number.isFinite(parsed) && parsed > 0 ? parsed : 1;
  }, [searchParams]);

  return { get, set, page, searchParams };
}

/** `value` if it is one of `allowed`, else undefined (unknown URL values are ignored). */
export function oneOf<T extends string>(value: string | undefined, allowed: readonly T[]): T | undefined {
  return allowed.find((candidate) => candidate === value);
}
