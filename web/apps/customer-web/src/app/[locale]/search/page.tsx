import { Skeleton } from "@adamago/ui/components/skeleton";
import type { Metadata } from "next";
import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";

import { SearchView } from "@/components/search-view";
import { SiteFooter, SiteHeader } from "@/components/site-header";
import { OfflineBanner } from "@/components/states";

export async function generateMetadata({ params }: { params: Promise<{ locale: Locale }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "search" });
  return { title: t("title") };
}

/** A static shell; results load in the browser for the typed text and the chosen location. */
export default async function SearchPage() {
  const t = await getTranslations("search");
  return (
    <>
      <SiteHeader />
      <OfflineBanner />
      <main className="mx-auto flex w-full max-w-5xl flex-col gap-4 px-4 py-6">
        <h1 className="font-display text-h1">{t("title")}</h1>
        <Suspense fallback={<Skeleton className="h-12 w-full" />}>
          <SearchView />
        </Suspense>
      </main>
      <SiteFooter />
    </>
  );
}
