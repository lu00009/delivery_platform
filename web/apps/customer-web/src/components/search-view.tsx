"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Input } from "@adamago/ui/components/input";
import { Skeleton } from "@adamago/ui/components/skeleton";
import { Thumb } from "@adamago/ui/components/thumb";
import { cn } from "@adamago/ui/lib/cn";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { useEffect, useId, useState } from "react";

import { browserApi } from "@/lib/browser-api";
import { DEFAULT_LOCATION } from "@/lib/location";

import { useDeliveryLocation } from "./address-picker";
import { MerchantCard, OpenBadge, Price, productHref } from "./cards";
import { EmptyState, LoadError } from "./states";

type Category = Schemas["MerchantCategory"];
const CATEGORIES: Category[] = ["food", "grocery_shop", "pharmacy"];
export const SEARCH_DEBOUNCE_MS = 300;

function isCategory(value: string | null): value is Category {
  return (CATEGORIES as (string | null)[]).includes(value);
}

/** `value`, once it has stopped changing for `delay` ms. */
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

/**
 * Merchants (filtered by category and "open now") and products matching the
 * text, near the chosen location. Filters live in the URL, so a search can be shared.
 */
export function SearchView() {
  const t = useTranslations("search");
  const tShop = useTranslations("shop");
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const location = useDeliveryLocation() ?? DEFAULT_LOCATION;
  const inputId = useId();

  const [text, setText] = useState(params.get("q") ?? "");
  const categoryParam = params.get("category");
  const category = isCategory(categoryParam) ? categoryParam : null;
  const openNow = params.get("open") === "1";
  // Chips for the merchant types that are on (all of them until the list loads). A switched-off
  // type in the URL keeps its chip so the filter can still be cleared.
  const active = useQuery({
    queryKey: ["merchant-categories"],
    queryFn: () => unwrap(browserApi.GET("/api/v1/merchant-categories")),
  });
  const categories = CATEGORIES.filter((c) => !active.data || active.data.categories.includes(c) || c === category);
  const q = useDebounced(text.trim(), SEARCH_DEBOUNCE_MS);
  const searching = q.length >= 2;

  // Keep the URL in step with the debounced text (replace: no history entry per keystroke).
  useEffect(() => {
    const next = new URLSearchParams(params.toString());
    if (q) next.set("q", q);
    else next.delete("q");
    if (next.toString() !== params.toString()) router.replace(`${pathname}?${next.toString()}`, { scroll: false });
  }, [q, params, pathname, router]);

  function setFilter(key: "category" | "open", value: string | null) {
    const next = new URLSearchParams(params.toString());
    if (value) next.set(key, value);
    else next.delete(key);
    router.replace(`${pathname}?${next.toString()}`, { scroll: false });
  }

  const merchants = useQuery({
    queryKey: ["search-merchants", q, category, openNow, location.lat, location.lng],
    queryFn: () =>
      unwrap(
        browserApi.GET("/api/v1/merchants", {
          params: {
            query: {
              lat: location.lat,
              lng: location.lng,
              page_size: 30,
              open_now: openNow,
              ...(category ? { category } : {}),
              ...(searching ? { q } : {}),
            },
          },
        }),
      ),
    placeholderData: keepPreviousData,
  });

  const products = useQuery({
    queryKey: ["search-products", q, location.lat, location.lng],
    queryFn: () =>
      unwrap(browserApi.GET("/api/v1/search", { params: { query: { q, lat: location.lat, lng: location.lng } } })),
    enabled: searching,
    placeholderData: keepPreviousData,
  });

  // Products have no category of their own here: the category filter keeps the
  // products of the merchants it lists; "open now" keeps those of open merchants.
  const listed = new Set(merchants.data?.items.map((m) => m.id));
  const productHits = (products.data?.products ?? []).filter(
    (p) => (!openNow || p.merchant.is_open_now) && (!category || listed.has(p.merchant.id)),
  );

  const chip = (active: boolean) =>
    cn(
      "min-h-10 rounded-chip border px-3 text-body-sm",
      active ? "border-action bg-primary-soft font-medium text-on-primary-soft" : "border-border bg-surface text-text-secondary",
    );

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3">
        <label htmlFor={inputId} className="sr-only">
          {t("label")}
        </label>
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-5 -translate-y-1/2 text-text-secondary" aria-hidden />
          <Input
            id={inputId}
            type="search"
            autoFocus
            enterKeyHint="search"
            maxLength={100}
            placeholder={t("placeholder")}
            className="pl-10"
            value={text}
            onChange={(event) => {
              setText(event.target.value);
            }}
          />
        </div>
        <div className="flex flex-wrap gap-2" role="group" aria-label={t("filters")}>
          <button type="button" className={chip(category === null)} aria-pressed={category === null} onClick={() => { setFilter("category", null); }}>
            {t("all")}
          </button>
          {categories.map((c) => (
            <button key={c} type="button" className={chip(category === c)} aria-pressed={category === c} onClick={() => { setFilter("category", category === c ? null : c); }}>
              {tShop(`category.${c}`)}
            </button>
          ))}
          <button type="button" className={chip(openNow)} aria-pressed={openNow} onClick={() => { setFilter("open", openNow ? null : "1"); }}>
            {t("openNow")}
          </button>
        </div>
        {text.trim().length === 1 ? <p className="text-body-sm text-text-secondary">{t("minLength")}</p> : null}
      </div>

      {searching ? (
        <section aria-labelledby="product-results" className="flex flex-col gap-3">
          <h2 id="product-results" className="font-display text-h2">
            {t("products")}
          </h2>
          {products.isPending ? (
            <ResultSkeleton />
          ) : products.isError ? (
            <LoadError error={products.error} onRetry={() => void products.refetch()} />
          ) : productHits.length === 0 ? (
            <EmptyState title={t("noProducts")} />
          ) : (
            <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {productHits.map((p) => (
                <li key={p.id}>
                  <Link href={productHref(p.merchant, p.id)} className="flex gap-3 rounded-card border border-border bg-surface shadow-card p-3 hover:border-action">
                    <Thumb src={p.thumbnail_url} iconKey={p.icon_key} alt="" className="size-16 shrink-0 rounded-input" />
                    <span className="flex min-w-0 flex-1 flex-col gap-1">
                      <span className="text-title">{p.name}</span>
                      <span className="flex flex-wrap items-center gap-2 text-body-sm text-text-secondary">
                        {p.merchant.name} <OpenBadge open={p.merchant.is_open_now} />
                      </span>
                      <Price santim={p.price_santim} className="font-medium" />
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : null}

      <section aria-labelledby="merchant-results" className="flex flex-col gap-3">
        <h2 id="merchant-results" className="font-display text-h2">
          {t("merchants")}
        </h2>
        {merchants.isPending ? (
          <ResultSkeleton />
        ) : merchants.isError ? (
          <LoadError error={merchants.error} onRetry={() => void merchants.refetch()} />
        ) : merchants.data.items.length === 0 ? (
          <EmptyState title={t("noMerchants")} body={t("noMerchantsBody")} />
        ) : (
          <ul className={cn("grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3", merchants.isPlaceholderData && "opacity-60")}>
            {merchants.data.items.map((m) => (
              <li key={m.id}>
                <MerchantCard merchant={m} />
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function ResultSkeleton() {
  return (
    <div className="grid grid-cols-1 gap-3 md:grid-cols-2" aria-busy="true">
      {[0, 1, 2, 3].map((i) => (
        <Skeleton key={i} className="h-24 w-full rounded-card" />
      ))}
    </div>
  );
}
