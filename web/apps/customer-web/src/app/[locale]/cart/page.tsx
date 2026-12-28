import type { Metadata } from "next";
import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { CartView } from "@/components/cart-view";
import { SitePage } from "@/components/site-page";

export async function generateMetadata({ params }: { params: Promise<{ locale: Locale }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "cart" });
  return { title: t("title"), robots: { index: false } };
}

export default async function CartPage() {
  const t = await getTranslations("cart");
  return (
    <SitePage className="flex flex-col gap-5">
        <h1 className="font-display text-display">{t("title")}</h1>
        <CartView />
    </SitePage>
  );
}
