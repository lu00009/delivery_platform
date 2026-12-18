import type { Metadata } from "next";
import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { CartView } from "@/components/cart-view";
import { SiteHeader } from "@/components/site-header";
import { OfflineBanner } from "@/components/states";

export async function generateMetadata({ params }: { params: Promise<{ locale: Locale }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "cart" });
  return { title: t("title"), robots: { index: false } };
}

export default async function CartPage() {
  const t = await getTranslations("cart");
  return (
    <>
      <SiteHeader />
      <OfflineBanner />
      <main className="mx-auto flex w-full max-w-3xl flex-col gap-4 px-4 py-6">
        <h1 className="font-display text-h1">{t("title")}</h1>
        <CartView />
      </main>
    </>
  );
}
