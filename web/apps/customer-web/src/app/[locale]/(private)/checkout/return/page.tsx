import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { PaymentReturn } from "@/components/payment-return";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("payment");
  return { title: t("title"), robots: { index: false } };
}

/**
 * Where the payment provider sends the customer back (the API's
 * PAYMENT_RETURN_URL). Its query parameters are never read: see PaymentReturn.
 */
export default async function PaymentReturnPage() {
  const t = await getTranslations("payment");
  return (
    <div className="mx-auto flex max-w-lg flex-col gap-6">
      <h1 className="font-display text-display">{t("title")}</h1>
      <PaymentReturn />
    </div>
  );
}
