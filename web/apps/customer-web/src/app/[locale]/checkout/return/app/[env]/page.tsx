import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { headers } from "next/headers";
import { notFound } from "next/navigation";

import { AppReturn } from "@/components/app-return";
import { appReturnLink } from "@/lib/app-return";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("payment");
  return { title: t("title"), robots: { index: false } };
}

/**
 * Where the payment provider sends a customer who pays in the app: opens the
 * app again. Public, because the app's customer is not signed in here. Like
 * the website's own return page it proves nothing about the payment: the app
 * asks the API.
 */
export default async function AppReturnPage({ params }: { params: Promise<{ env: string }> }) {
  const link = appReturnLink((await params).env);
  if (!link) notFound();
  const isIos = /iPhone|iPad|iPod/.test((await headers()).get("user-agent") ?? "");
  const t = await getTranslations("payment");
  return (
    <main className="mx-auto flex min-h-dvh max-w-lg flex-col items-center justify-center gap-4 p-4 text-center">
      <h1 className="font-display text-title">{t("appReturnTitle")}</h1>
      <p className="text-body-sm text-text-secondary">{t("appReturnBody")}</p>
      {isIos ? <p className="text-body">{t("appReturnClose")}</p> : <AppReturn link={link} label={t("appReturnOpen")} />}
    </main>
  );
}
