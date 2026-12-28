import type { Metadata } from "next";
import Link from "next/link";
import { getTranslations } from "next-intl/server";

import { OrdersList } from "@/components/orders-list";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("orders");
  return { title: t("title"), robots: { index: false } };
}

export default async function OrdersPage() {
  const t = await getTranslations("orders");
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="font-display text-display">{t("title")}</h1>
        <Link href="/account" className="text-body-sm text-action underline-offset-4 hover:underline">
          {t("account")}
        </Link>
      </div>
      <OrdersList />
    </div>
  );
}
