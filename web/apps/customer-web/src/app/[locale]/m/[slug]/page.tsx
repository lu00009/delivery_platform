import { Notice } from "@adamago/ui/components/notice";
import { EmptyState } from "@adamago/ui/components/states";
import type { Schemas } from "@adamago/api-client";
import { Thumb } from "@adamago/ui/components/thumb";
import { cn } from "@adamago/ui/lib/cn";
import { storeIconKeys } from "@adamago/ui/lib/store-icons";
import { Clock, MapPin, Star } from "lucide-react";
import type { Metadata } from "next";
import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { CATEGORY_TINT, CategoryIcon, merchantHref, MerchantLogo, OpenBadge } from "@/components/cards";
import { CONTAINER } from "@/components/container";
import { MenuSection } from "@/components/menu-section";
import { MerchantDistance } from "@/components/merchant-distance";
import { SectionNav } from "@/components/section-nav";
import { SitePage } from "@/components/site-page";
import { getMerchant } from "@/lib/public-fetch";

export const revalidate = 60;

export function generateStaticParams() {
  return [];
}

type Params = Promise<{ locale: Locale; slug: string }>;

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { slug } = await params;
  const merchant = await getMerchant(decodeURIComponent(slug));
  const image = merchant.cover_url ?? merchant.logo_url;
  const canonical = merchantHref(merchant);
  return {
    title: merchant.name,
    description: merchant.description ?? undefined,
    alternates: { canonical },
    openGraph: {
      title: merchant.name,
      description: merchant.description ?? undefined,
      url: canonical,
      images: image ? [{ url: image, alt: merchant.name }] : undefined,
    },
  };
}

/** Today's hours, by the weekday in Adama (0 = Monday, like the API). */
function todaysHours(hours: Schemas["HoursOut"][]): Schemas["HoursOut"] | undefined {
  const day = new Intl.DateTimeFormat("en-US", { weekday: "short", timeZone: "Africa/Addis_Ababa" }).format(
    new Date(),
  );
  const weekday = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].indexOf(day);
  return hours.find((h) => h.weekday === weekday);
}

export default async function MerchantPage({ params }: { params: Params }) {
  const { slug } = await params;
  const t = await getTranslations("shop");
  const merchant = await getMerchant(decodeURIComponent(slug));
  const ref = { id: merchant.id, slug: merchant.slug, name: merchant.name, isOpenNow: merchant.is_open_now };
  const today = todaysHours(merchant.hours);

  return (
    <SitePage bleed>
      <header className="border-b border-border bg-surface">
        <div className={cn(CONTAINER, "flex flex-col gap-5 py-6 sm:py-8")}>
          {merchant.cover_url ? (
            <Thumb
              src={merchant.cover_url}
              alt=""
              priority
              iconKey={storeIconKeys[merchant.category]}
              iconSize={168}
              className="h-40 w-full rounded-card sm:h-64"
            />
          ) : null}
          <div className="flex items-start gap-4 sm:items-center sm:gap-6">
            {merchant.logo_url ? (
              <MerchantLogo merchant={merchant} className="size-16 sm:size-24" />
            ) : merchant.cover_url ? null : (
              <Thumb
                src={null}
                alt=""
                iconKey={storeIconKeys[merchant.category]}
                iconSize={128}
                className={cn("size-20 shrink-0 rounded-card sm:size-32 [&_img]:size-14 sm:[&_img]:size-24", CATEGORY_TINT[merchant.category])}
              />
            )}
            <div className="flex min-w-0 flex-col gap-2">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <h1 className="font-display text-h1 sm:text-display">{merchant.name}</h1>
                <OpenBadge open={merchant.is_open_now} />
              </div>
              {merchant.description ? <p className="text-body text-text-secondary">{merchant.description}</p> : null}
              <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-body-sm text-text-secondary">
                {merchant.rating_avg !== null ? (
                  <span className="flex items-center gap-1.5 font-medium text-text">
                    <Star className="size-4 fill-current" aria-hidden />
                    {merchant.rating_avg.toFixed(1)} ({merchant.rating_count})
                  </span>
                ) : null}
                <span className="flex items-center gap-1.5">
                  <CategoryIcon category={merchant.category} className="size-4" />
                  {t(`category.${merchant.category}`)}
                </span>
                {today ? (
                  <span className="flex items-center gap-1.5">
                    <Clock className="size-4" aria-hidden />
                    {today.closed || !today.opens_at || !today.closes_at
                      ? t("closedToday")
                      : t("hoursToday", { opens: today.opens_at.slice(0, 5), closes: today.closes_at.slice(0, 5) })}
                  </span>
                ) : null}
                <span className="flex items-center gap-1.5">
                  <MapPin className="size-4 shrink-0" aria-hidden />
                  <span>
                    {merchant.address_text ? `${merchant.address_text} · ` : null}
                    <MerchantDistance lat={merchant.latitude} lng={merchant.longitude} />
                  </span>
                </span>
              </p>
            </div>
          </div>
        </div>
      </header>

      {merchant.sections.length > 1 ? (
        <SectionNav sections={merchant.sections.map(({ id, name }) => ({ id, name }))} />
      ) : null}

      <div className={cn(CONTAINER, "flex flex-col gap-10 py-6 sm:py-8")}>
        {!merchant.is_open_now ? <Notice role="status">{t("merchantClosedNotice")}</Notice> : null}

        {merchant.sections.length === 0 ? (
          <EmptyState title={t("emptyMenu")} />
        ) : (
          merchant.sections.map((section) => <MenuSection key={section.id} section={section} merchant={ref} />)
        )}
      </div>
    </SitePage>
  );
}
