import "../globals.css";

import { AppProviders } from "@adamago/ui/app/providers";
import { LOCALES } from "@adamago/ui/lib/locale";
import { THEME_COOKIE } from "@adamago/ui/lib/theme";
import type { Metadata, Viewport } from "next";
import { notFound } from "next/navigation";
import { hasLocale, NextIntlClientProvider } from "next-intl";
import { getTranslations } from "next-intl/server";
import type { ReactNode } from "react";

import { ClientProviders } from "@/components/client-providers";
import { env } from "@/env";

export function generateStaticParams() {
  return LOCALES.map((locale) => ({ locale }));
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale: hasLocale(LOCALES, locale) ? locale : "en", namespace: "customer" });
  return {
    metadataBase: new URL(env.SITE_URL),
    title: { default: t("title"), template: `%s · ${t("title")}` },
    description: t("tagline"),
    openGraph: { siteName: t("title"), type: "website" },
  };
}

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

// Public pages are cached (ISR) for everyone, so the server cannot render the
// theme cookie into <html>: this runs before the first paint instead.
const THEME_SCRIPT = `(function(){try{var m=document.cookie.match(/(?:^|; )${THEME_COOKIE}=(light|dark)/);if(m)document.documentElement.dataset.theme=m[1];}catch(e){}})();`;

export default async function LocaleLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  if (!hasLocale(LOCALES, locale)) notFound();
  const tileHost = env.MAP_TILE_HOSTS[0] ?? "https://tile.openstreetmap.org";
  return (
    <html lang={locale} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body className="min-h-dvh bg-bg font-sans text-body text-text antialiased">
        <NextIntlClientProvider>
          <AppProviders>
            <ClientProviders mapTileUrl={`${tileHost}/{z}/{x}/{y}.png`} googleClientId={env.GOOGLE_CLIENT_ID}>{children}</ClientProviders>
          </AppProviders>
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
