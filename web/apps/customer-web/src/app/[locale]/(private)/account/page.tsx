import { LanguageSwitcher } from "@adamago/ui/app/language-switcher";
import { SignOutButton } from "@adamago/ui/app/sign-out-button";
import { ThemeToggle } from "@adamago/ui/app/theme-toggle";
import { parseTheme, THEME_COOKIE } from "@adamago/ui/lib/theme";
import { cookies } from "next/headers";
import Link from "next/link";
import { getTranslations } from "next-intl/server";

import { authConfig } from "@/lib/auth";

export default async function AccountPage() {
  const t = await getTranslations("customer");
  const theme = parseTheme((await cookies()).get(THEME_COOKIE)?.value);
  return (
    <section className="mx-auto flex max-w-lg flex-col gap-6">
      <h1 className="font-display text-h1">{t("accountTitle")}</h1>
      <Link href="/orders" className="text-title text-brand-pressed underline-offset-4 hover:underline">
        {t("myOrders")}
      </Link>
      <div className="flex flex-wrap items-center gap-3">
        <LanguageSwitcher />
        <ThemeToggle initial={theme} />
      </div>
      <SignOutButton loginPath={authConfig.loginPath} />
    </section>
  );
}
