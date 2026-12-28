import { Skeleton } from "@adamago/ui/components/skeleton";
import type { Metadata } from "next";
import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";

import { SearchView } from "@/components/search-view";
import { SitePage } from "@/components/site-page";

export async function generateMetadata({ params }: { params: Promise<{ locale: Locale }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "search" });
  return { title: t("title") };
}

/** A static shell; results load in the browser for the typed text and the chosen location. */
export default async function SearchPage() {
  const t = await getTranslations("search");
  return (
    <SitePage search={false} className="flex flex-col gap-4">
        <h1 className="font-display text-display">{t("title")}</h1>
        <Suspense fallback={<Skeleton className="h-14 w-full" />}>
          <SearchView />
        </Suspense>
    </SitePage>
  );
}
