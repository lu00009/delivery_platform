import "./globals.css";

import { AppProviders } from "@adamago/ui/app/providers";
import { parseTheme, THEME_COOKIE, themeAttribute } from "@adamago/ui/lib/theme";
import type { Metadata } from "next";
import { cookies } from "next/headers";
import { NextIntlClientProvider } from "next-intl";
import { getLocale, getTranslations } from "next-intl/server";
import type { ReactNode } from "react";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("admin");
  return { title: t("title"), robots: { index: false, follow: false } };
}

export default async function RootLayout({ children }: { children: ReactNode }) {
  const locale = await getLocale();
  const theme = parseTheme((await cookies()).get(THEME_COOKIE)?.value);
  return (
    <html lang={locale} data-theme={themeAttribute(theme)}>
      <body className="min-h-dvh bg-bg font-sans text-body text-text antialiased">
        <NextIntlClientProvider>
          {/* English only: unknown codes may show the API's English message. */}
          <AppProviders errors={{ serverMessageFallback: true }}>{children}</AppProviders>
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
