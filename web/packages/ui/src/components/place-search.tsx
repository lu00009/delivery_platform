"use client";

import { type ApiClient, unwrap } from "@adamago/api-client";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";

import { cn } from "../lib/cn";
import {
  addRecentPlace,
  parseRecentPlaces,
  type Place,
  PLACE_QUERY_MAX,
  PLACE_QUERY_MIN,
  PLACE_SEARCH_DELAY_MS,
  placeIcon,
  type Point,
} from "../lib/places";
import { useApiErrorText } from "../lib/use-api-error-toast";
import { useDebounced } from "../lib/use-places";
import { Button } from "./button";
import { Field } from "./field";
import { Input } from "./input";
import { Skeleton } from "./skeleton";

function readRecent(key: string): Place[] {
  try {
    return parseRecentPlaces(window.localStorage.getItem(key));
  } catch {
    return []; // storage is blocked
  }
}

function writeRecent(key: string, places: Place[]): void {
  try {
    window.localStorage.setItem(key, JSON.stringify(places));
  } catch {
    // storage is blocked or full: recent places are only a convenience
  }
}

/**
 * Search box above a map: type a place, choose it, and the map moves there.
 * Places we do not deliver to are listed but cannot be chosen.
 */
export function PlaceSearch({
  api,
  near,
  userId,
  onSelect,
}: {
  api: ApiClient;
  /** Results close to this point come first. */
  near: Point;
  /** Null while signed out: search needs an account. Recent places are kept per account. */
  userId: string | null;
  onSelect: (place: Place) => void;
}) {
  const t = useTranslations("places");
  const locale = useLocale();
  const errorText = useApiErrorText();
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  const [recent, setRecent] = useState<Place[]>([]);
  const typed = text.trim();
  const q = useDebounced(typed, PLACE_SEARCH_DELAY_MS);
  // About 1 km: moving the pin a little must not search again.
  const lat = Number(near.lat.toFixed(2));
  const lng = Number(near.lng.toFixed(2));
  const storageKey = `ag-recent-places.${userId ?? ""}`;

  const searching = open && userId !== null && typed.length >= PLACE_QUERY_MIN;
  const query = useQuery({
    queryKey: ["places", "search", userId, locale, q, lat, lng],
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/geo/search", {
          params: { query: { q, lat, lng }, header: { "accept-language": locale } },
          signal,
        }),
      ),
    enabled: searching && q.length >= PLACE_QUERY_MIN,
    placeholderData: keepPreviousData,
    staleTime: 5 * 60_000,
    retry: false, // the next keystroke searches again
    meta: { silent: true }, // the error is shown here
  });

  function select(place: Place) {
    const next = addRecentPlace(readRecent(storageKey), place);
    writeRecent(storageKey, next);
    setRecent(next);
    setText(place.name);
    setOpen(false);
    onSelect(place);
  }

  let results = null;
  if (searching) {
    const waiting = q !== typed || query.isPending || query.isPlaceholderData;
    if (query.isError && !waiting) {
      results = (
        <div role="alert" className="flex flex-wrap items-center justify-between gap-2 p-3 text-body-sm text-error">
          {errorText(query.error).message}
          <Button type="button" size="sm" variant="secondary" onClick={() => void query.refetch()}>
            {t("retry")}
          </Button>
        </div>
      );
    } else if (waiting && !query.data?.items.length) {
      results = (
        <div role="status" aria-label={t("searching")} className="flex flex-col gap-2 p-3">
          <Skeleton className="h-5 w-2/3" />
          <Skeleton className="h-5 w-1/2" />
        </div>
      );
    } else if (query.data?.items.length) {
      results = <PlaceList label={t("results")} places={query.data.items} attribution={query.data.attribution} onSelect={select} />;
    } else {
      results = (
        <p role="status" className="p-3 text-body-sm text-text-secondary">
          {t("empty")}
        </p>
      );
    }
  } else if (open && typed === "" && recent.length > 0) {
    results = <PlaceList label={t("recent")} showLabel places={recent} attribution={null} onSelect={select} />;
  }

  return (
    <div className="flex flex-col gap-2">
      <Field label={t("label")} hint={userId === null ? t("signIn") : undefined}>
        {(props) => (
          <span className="relative block">
            <Search aria-hidden className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-text-secondary" />
            <Input
              {...props}
              type="search"
              className="pl-9"
              autoComplete="off"
              maxLength={PLACE_QUERY_MAX}
              placeholder={t("placeholder")}
              disabled={userId === null}
              value={text}
              onFocus={() => {
                setRecent(readRecent(storageKey));
                setOpen(true);
              }}
              onClick={() => {
                setOpen(true);
              }}
              onChange={(event) => {
                setText(event.target.value);
                setOpen(true);
              }}
              onKeyDown={(event) => {
                // Inside a form, Enter would send the form.
                if (event.key === "Enter") event.preventDefault();
              }}
            />
          </span>
        )}
      </Field>
      {results ? (
        <div className="max-h-72 overflow-y-auto rounded-card border border-border bg-surface">{results}</div>
      ) : null}
    </div>
  );
}

/** Places to choose from; those outside the delivery area are greyed. */
export function PlaceList({
  label,
  showLabel = false,
  places,
  attribution,
  onSelect,
}: {
  label: string;
  showLabel?: boolean;
  places: Place[];
  attribution: string | null;
  onSelect: (place: Place) => void;
}) {
  const t = useTranslations("places");
  return (
    <>
      {showLabel ? <p className="px-3 pt-3 text-caption text-text-secondary">{label}</p> : null}
      <ul aria-label={label}>
        {places.map((place) => {
          const Icon = placeIcon(place);
          const detail = [place.in_zone ? null : t("outside"), place.area].filter(Boolean).join(" · ");
          return (
            <li key={`${place.source}/${String(place.lat)}/${String(place.lng)}/${place.name}`}>
              <button
                type="button"
                disabled={!place.in_zone}
                className={cn(
                  "flex min-h-control w-full items-center gap-3 px-3 py-2 text-left text-body-sm",
                  place.in_zone ? "hover:bg-surface-2" : "cursor-not-allowed text-text-secondary",
                )}
                onClick={() => {
                  onSelect(place);
                }}
              >
                <Icon aria-hidden className={cn("size-5 shrink-0 text-text-secondary", !place.in_zone && "opacity-40")} />
                <span className="min-w-0 flex-1">
                  <span className="block truncate">{place.name}</span>
                  {detail ? <span className="block truncate text-caption font-normal text-text-secondary">{detail}</span> : null}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
      {attribution ? <p className="px-3 pb-2 text-caption font-normal text-text-secondary">{attribution}</p> : null}
    </>
  );
}
