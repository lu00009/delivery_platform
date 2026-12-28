"use client";

import { choiceVariants } from "@adamago/ui/components/choice";
import { EmptyState } from "@adamago/ui/components/states";
import { type Schemas, unwrap } from "@adamago/api-client";
import { Input } from "@adamago/ui/components/input";
import { Skeleton } from "@adamago/ui/components/skeleton";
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
import { MERCHANT_GRID, MerchantCard, OpenBadge, PRODUCT_GRID, productHref, ProductTile } from "./cards";
import { LoadError } from "./states";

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

  const chip = (active: boolean) => choiceVariants({ shape: "chip", selected: active });

  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-col gap-3">
        <label htmlFor={inputId} className="sr-only">
          {t("label")}
        </label>
        <div className="relative">
          <Search className="pointer-events-none absolute left-4 top-1/2 size-5 -translate-y-1/2 text-text-secondary" aria-hidden />
          <Input
            id={inputId}
            type="search"
            autoFocus
            enterKeyHint="search"
            maxLength={100}
            placeholder={t("placeholder")}
            className="h-14 pl-12 text-body"
            value={text}
            onChange={(event) => {
              setText(event.target.value);
            }}
          />
        </div>
        <div className="-mx-4 flex gap-2 overflow-x-auto px-4 py-0.5 [scrollbar-width:none] sm:mx-0 sm:flex-wrap sm:px-0" role="group" aria-label={t("filters")}>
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
        <section aria-labelledby="product-results" className="flex flex-col gap-4">
          <h2 id="product-results" className="font-display text-h1">
            {t("products")}
          </h2>
          {products.isPending ? (
            <ResultSkeleton grid={PRODUCT_GRID} />
          ) : products.isError ? (
            <LoadError error={products.error} onRetry={() => void products.refetch()} />
          ) : productHits.length === 0 ? (
            <EmptyState title={t("noProducts")} />
          ) : (
            <ul className={PRODUCT_GRID}>
              {productHits.map((p) => (
                <li key={p.id}>
                  <Link href={productHref(p.merchant, p.id)} className="group flex h-full flex-col gap-3 rounded-card">
                    <ProductTile name={p.name} priceSantim={p.price_santim} imageUrl={p.thumbnail_url} iconKey={p.icon_key}>
                      <span className="flex flex-wrap items-center gap-2 text-body-sm text-text-secondary">
                        {p.merchant.name} {p.merchant.is_open_now ? null : <OpenBadge open={false} />}
                      </span>
                    </ProductTile>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : null}

      <section aria-labelledby="merchant-results" className="flex flex-col gap-4">
        <h2 id="merchant-results" className="font-display text-h1">
          {t("merchants")}
        </h2>
        {merchants.isPending ? (
          <ResultSkeleton grid={MERCHANT_GRID} />
        ) : merchants.isError ? (
          <LoadError error={merchants.error} onRetry={() => void merchants.refetch()} />
        ) : merchants.data.items.length === 0 ? (
          <EmptyState title={t("noMerchants")} body={t("noMerchantsBody")} />
        ) : (
          <ul className={cn(MERCHANT_GRID, merchants.isPlaceholderData && "opacity-60")}>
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

function ResultSkeleton({ grid }: { grid: string }) {
  return (
    <div className={grid} aria-busy="true">
      {[0, 1, 2, 3].map((i) => (
        <Skeleton key={i} className="aspect-[4/3] w-full rounded-card" />
      ))}
    </div>
  );
}
