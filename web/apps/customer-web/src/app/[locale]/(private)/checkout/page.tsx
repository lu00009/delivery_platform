import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { CheckoutView } from "@/components/checkout-view";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("checkout");
  return { title: t("title"), robots: { index: false } };
}

export default async function CheckoutPage() {
  const t = await getTranslations("checkout");
  return (
    <div className="flex flex-col gap-5">
      <h1 className="font-display text-display">{t("title")}</h1>
      <CheckoutView />
    </div>
  );
}
