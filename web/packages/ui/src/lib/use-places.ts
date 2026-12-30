"use client";

import { type ApiClient, unwrap } from "@adamago/api-client";
import { useQuery } from "@tanstack/react-query";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import type { Point } from "./places";

const PIN_DELAY_MS = 400;

export function useDebounced<T>(value: T, delay: number): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebounced(value);
    }, delay);
    return () => {
      clearTimeout(timer);
    };
  }, [value, delay]);
  return debounced;
}

/** A pin's name ("Near Adama University"), or null while unknown. */
export function usePinName(api: ApiClient, point: Point | null): string | null {
  const t = useTranslations("places");
  const locale = useLocale();
  const lat = useDebounced(point?.lat, PIN_DELAY_MS);
  const lng = useDebounced(point?.lng, PIN_DELAY_MS);
  const settled = point !== null && point.lat === lat && point.lng === lng;
  const query = useQuery({
    queryKey: ["places", "reverse", locale, lat, lng],
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/geo/reverse", {
          params: { query: { lat: lat ?? 0, lng: lng ?? 0 }, header: { "accept-language": locale } },
          signal,
        }),
      ),
    enabled: settled,
    staleTime: 5 * 60_000,
    meta: { silent: true }, // only a nicer label: the pin works without it
  });
  if (!settled || !query.data?.name) return null;
  return query.data.source === "landmark" ? t("near", { name: query.data.name }) : query.data.name;
}

/** False when we do not deliver to the point; null while unknown (checked again on the server). */
export function useInZone(api: ApiClient, point: Point | null): boolean | null {
  const lat = useDebounced(point?.lat, PIN_DELAY_MS);
  const lng = useDebounced(point?.lng, PIN_DELAY_MS);
  const settled = point !== null && point.lat === lat && point.lng === lng;
  const query = useQuery({
    queryKey: ["places", "zone", lat, lng],
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/zones/check", { params: { query: { lat: lat ?? 0, lng: lng ?? 0 } }, signal })),
    enabled: settled,
    meta: { silent: true },
  });
  return settled ? (query.data?.inside ?? null) : null;
}
