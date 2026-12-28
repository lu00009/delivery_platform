import { ItemIcon } from "@adamago/ui/components/item-icon";
import { EmptyState } from "@adamago/ui/components/states";
import { cn } from "@adamago/ui/lib/cn";
import { storeIconKeys } from "@adamago/ui/lib/store-icons";
import { type Schemas, unwrap } from "@adamago/api-client";
import { notFound } from "next/navigation";
import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { MERCHANT_GRID, MerchantCard } from "@/components/cards";
import { CONTAINER } from "@/components/container";
import { HeroPictures } from "@/components/hero-pictures";
import { SearchBox } from "@/components/search-box";
import { SitePage } from "@/components/site-page";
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
  const tCustomer = await getTranslations("customer");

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
    <SitePage bleed search={false}>
      <div className="bg-primary-soft text-on-primary-soft">
        <div className={cn(CONTAINER, "flex items-center justify-between gap-8 py-8 md:py-6")}>
          <div className="flex w-full max-w-xl flex-col gap-5">
            <div className="flex flex-col gap-2">
              <h1 className="font-display text-display">{t("homeTitle")}</h1>
              <p className="text-body">{tCustomer("tagline")}</p>
            </div>
            <SearchBox size="lg" />
          </div>
          <HeroPictures className="hidden shrink-0 md:block" />
        </div>
      </div>

      <div className={cn(CONTAINER, "flex flex-col gap-10 py-8")}>
        <ul
          className={cn(
            "grid gap-3 sm:gap-5",
            merchantCategories.length === 3 ? "grid-cols-3" : merchantCategories.length === 2 ? "grid-cols-2" : "grid-cols-1",
          )}
        >
          {merchantCategories.map((category) => {
            const children = categories.items.filter((c) => c.merchant_category === category);
            return (
              <li key={category}>
                <a
                  href={`/search?category=${category}`}
                  className="flex h-full flex-col items-center gap-2 rounded-card border border-border bg-surface p-3 text-center transition-colors hover:border-border-strong sm:flex-row sm:gap-4 sm:p-4 sm:text-left"
                >
                  <ItemIcon iconKey={storeIconKeys[category]} size={72} className="!bg-transparent" />
                  <span className="flex min-w-0 flex-col gap-0.5">
                    <span className="font-display text-label sm:text-title">{t(`category.${category}`)}</span>
                    <span className="hidden text-body-sm text-text-secondary sm:line-clamp-1">
                      {children.map((c) => categoryName(c, locale)).join(", ")}
                    </span>
                  </span>
                </a>
              </li>
            );
          })}
        </ul>

        <section aria-labelledby="nearby" className="flex flex-col gap-4">
          <h2 id="nearby" className="font-display text-h1">
            {isDefault ? t("nearAdama") : t("nearYou")}
          </h2>
          {merchants.items.length === 0 ? (
            <EmptyState title={t("noMerchantsTitle")} body={t("noMerchantsBody")} />
          ) : (
            <>
              {open.length === 0 ? <p className="text-body-sm text-text-secondary">{t("allClosed")}</p> : null}
              <ul className={MERCHANT_GRID}>
                {[...open, ...closed].map((merchant, index) => (
                  <li key={merchant.id}>
                    <MerchantCard merchant={merchant} priority={index < 2} />
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>
      </div>
    </SitePage>
  );
}
