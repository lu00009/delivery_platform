import { Notice } from "@adamago/ui/components/notice";
import { EmptyState } from "@adamago/ui/components/states";
import type { Schemas } from "@adamago/api-client";
import { Thumb } from "@adamago/ui/components/thumb";
import { storeIconKeys } from "@adamago/ui/lib/store-icons";
import { Clock, MapPin, Star } from "lucide-react";
import type { Metadata } from "next";
import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { CategoryIcon, merchantHref, MerchantLogo, OpenBadge } from "@/components/cards";
import { MenuSection } from "@/components/menu-section";
import { MerchantDistance } from "@/components/merchant-distance";
import { SiteFooter, SiteHeader } from "@/components/site-header";
import { OfflineBanner } from "@/components/states";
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
    <>
      <SiteHeader />
      <OfflineBanner />
      <main className="mx-auto flex w-full max-w-5xl flex-col gap-6 px-4 py-6">
        <header className="flex flex-col gap-4 sm:flex-row sm:items-start">
          <Thumb
            src={merchant.cover_url}
            alt=""
            priority
            iconKey={storeIconKeys[merchant.category]}
            iconSize={128}
            className="aspect-[16/9] w-full rounded-card sm:w-72"
          />
          <div className="flex flex-col gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <MerchantLogo merchant={merchant} className="size-10" />
              <h1 className="font-display text-h1">{merchant.name}</h1>
              <OpenBadge open={merchant.is_open_now} />
            </div>
            {merchant.description ? <p className="text-body-sm text-text-secondary">{merchant.description}</p> : null}
            <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-body-sm text-text-secondary">
              <span className="flex items-center gap-1">
                <CategoryIcon category={merchant.category} className="size-4" />
                {t(`category.${merchant.category}`)}
              </span>
              <span className="flex items-center gap-1">
                <MapPin className="size-4" aria-hidden />
                <MerchantDistance lat={merchant.latitude} lng={merchant.longitude} />
              </span>
              {today ? (
                <span className="flex items-center gap-1">
                  <Clock className="size-4" aria-hidden />
                  {today.closed || !today.opens_at || !today.closes_at
                    ? t("closedToday")
                    : t("hoursToday", { opens: today.opens_at.slice(0, 5), closes: today.closes_at.slice(0, 5) })}
                </span>
              ) : null}
              {merchant.rating_avg !== null ? (
                <span className="flex items-center gap-1">
                  <Star className="size-4" aria-hidden />
                  {merchant.rating_avg.toFixed(1)} ({merchant.rating_count})
                </span>
              ) : null}
            </p>
            {merchant.address_text ? <p className="text-body-sm">{merchant.address_text}</p> : null}
          </div>
        </header>

        {!merchant.is_open_now ? (
          <Notice role="status">{t("merchantClosedNotice")}</Notice>
        ) : null}

        {merchant.sections.length === 0 ? (
          <EmptyState title={t("emptyMenu")} />
        ) : (
          merchant.sections.map((section) => <MenuSection key={section.id} section={section} merchant={ref} />)
        )}
      </main>
      <SiteFooter />
    </>
  );
}
