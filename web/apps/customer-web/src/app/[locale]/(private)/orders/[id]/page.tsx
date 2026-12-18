import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { getTranslations } from "next-intl/server";

import { OrderTracking } from "@/components/order-tracking";
import { env } from "@/env";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("orders");
  return { title: t("trackingTitle"), robots: { index: false } };
}

/** Live tracking: rendered per request, so the socket URL follows this environment's API_PUBLIC_URL. */
export default async function OrderPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!UUID.test(id)) notFound();
  const t = await getTranslations("orders");
  return (
    <div className="flex flex-col gap-4">
      <Link href="/orders" className="text-body-sm text-brand-pressed underline-offset-4 hover:underline">
        ← {t("title")}
      </Link>
      <h1 className="font-display text-h1">{t("trackingTitle")}</h1>
      <OrderTracking orderId={id} wsUrl={(env.API_PUBLIC_URL ?? env.API_BASE_URL).replace(/^http/, "ws")} />
    </div>
  );
}
