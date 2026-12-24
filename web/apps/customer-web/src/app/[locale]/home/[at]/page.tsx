import { type Schemas, unwrap } from "@adamago/api-client";
import { notFound } from "next/navigation";
import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { CategoryIcon, MerchantCard } from "@/components/cards";
import { SiteFooter, SiteHeader } from "@/components/site-header";
import { EmptyState, OfflineBanner } from "@/components/states";
import { DEFAULT_LOCATION, parseCell } from "@/lib/location";
import { publicApi } from "@/lib/public-api";

// ISR: one cached page per locale and location cell (lib/rewrite.ts), regenerated
// in the background at most every 60 s. Nothing here reads cookies.
export const revalidate = 60;

export function generateStaticParams() {
  return []; // rendered on first visit, then cached
}

const MERCHANT_CATEGORIES: Schemas["MerchantCategory"][] = ["food", "grocery_shop", "pharmacy"];

function categoryName(category: Schemas["CategoryTreeOut"], locale: string): string {
  if (locale === "am") return category.name_am;
  if (locale === "om") return category.name_om;
  return category.name_en;
}

export default async function HomePage({ params }: { params: Promise<{ locale: Locale; at: string }> }) {
  const { locale, at } = await params;
  const location = parseCell(at);
  if (!location) notFound();
  const t = await getTranslations("shop");

  const [merchants, categories, active] = await Promise.all([
    unwrap(
      publicApi.GET("/api/v1/merchants", {
        params: { query: { lat: location.lat, lng: location.lng, page_size: 50 } },
      }),
    ),
    unwrap(publicApi.GET("/api/v1/categories")),
    unwrap(publicApi.GET("/api/v1/merchant-categories")),
  ]);
  // Merchant types an admin switched off are not offered.
  const merchantCategories = MERCHANT_CATEGORIES.filter((c) => active.categories.includes(c));
  const open = merchants.items.filter((m) => m.is_open_now);
  const closed = merchants.items.filter((m) => !m.is_open_now);
  const isDefault = location === DEFAULT_LOCATION;

  return (
    <>
      <SiteHeader />
      <OfflineBanner />
      <main className="mx-auto flex w-full max-w-5xl flex-col gap-8 px-4 py-6">
        <section aria-labelledby="categories" className="flex flex-col gap-3">
          <h1 id="categories" className="font-display text-h1">
            {t("homeTitle")}
          </h1>
          <ul className="grid grid-cols-3 gap-2 sm:gap-4">
            {merchantCategories.map((category) => {
              const children = categories.items.filter((c) => c.merchant_category === category);
              return (
                <li key={category}>
                  <a
                    href={`/search?category=${category}`}
                    className="flex h-full flex-col items-center gap-1 rounded-card border border-border bg-surface shadow-card p-3 text-center hover:border-action sm:items-start sm:text-left"
                  >
                    <CategoryIcon category={category} className={`size-7 ${category === "food" ? "text-accent-text" : "text-text"}`} />
                    <span className="text-body-sm font-medium sm:text-title">{t(`category.${category}`)}</span>
                    <span className="hidden text-caption text-text-secondary sm:line-clamp-2">
                      {children.map((c) => categoryName(c, locale)).join(", ")}
                    </span>
                  </a>
                </li>
              );
            })}
          </ul>
        </section>

        <section aria-labelledby="nearby" className="flex flex-col gap-3">
          <h2 id="nearby" className="font-display text-h2">
            {isDefault ? t("nearAdama") : t("nearYou")}
          </h2>
          {merchants.items.length === 0 ? (
            <EmptyState title={t("noMerchantsTitle")} body={t("noMerchantsBody")} />
          ) : (
            <>
              {open.length === 0 ? <p className="text-body-sm text-text-secondary">{t("allClosed")}</p> : null}
              <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {[...open, ...closed].map((merchant, index) => (
                  <li key={merchant.id}>
                    <MerchantCard merchant={merchant} priority={index < 2} />
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
