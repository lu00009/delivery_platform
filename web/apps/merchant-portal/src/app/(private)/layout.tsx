import { AppHeader } from "@adamago/ui/app/app-header";
import { LanguageSwitcher } from "@adamago/ui/app/language-switcher";
import { SignOutButton } from "@adamago/ui/app/sign-out-button";
import { ThemeToggle } from "@adamago/ui/app/theme-toggle";
import { parseTheme, THEME_COOKIE } from "@adamago/ui/lib/theme";
import { cookies } from "next/headers";
import { getTranslations } from "next-intl/server";
import type { ReactNode } from "react";

import { authConfig } from "@/lib/auth";
import { requireSession } from "@/lib/server-auth";

/** Every page in this group needs a signed-in merchant owner or staff member (proxy.ts checks it first). */
export default async function PrivateLayout({ children }: { children: ReactNode }) {
  await requireSession();
  const t = await getTranslations("merchant");
  const theme = parseTheme((await cookies()).get(THEME_COOKIE)?.value);
  return (
    <>
      <AppHeader title={t("title")}>
        <LanguageSwitcher />
        <ThemeToggle initial={theme} />
        <SignOutButton loginPath={authConfig.loginPath} />
      </AppHeader>
      <main className="mx-auto w-full max-w-5xl px-4 py-8 md:px-8">{children}</main>
    </>
  );
}
