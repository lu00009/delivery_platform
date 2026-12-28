import { LanguageSwitcher } from "@adamago/ui/app/language-switcher";
import { SignOutButton } from "@adamago/ui/app/sign-out-button";
import { ThemeToggle } from "@adamago/ui/app/theme-toggle";
import { Card } from "@adamago/ui/components/card";
import { parseTheme, THEME_COOKIE } from "@adamago/ui/lib/theme";
import { ChevronRight, ReceiptText } from "lucide-react";
import { cookies } from "next/headers";
import Link from "next/link";
import { getTranslations } from "next-intl/server";

import { authConfig } from "@/lib/auth";

export default async function AccountPage() {
  const t = await getTranslations();
  const theme = parseTheme((await cookies()).get(THEME_COOKIE)?.value);
  return (
    <section className="flex max-w-xl flex-col gap-5">
      <h1 className="font-display text-display">{t("customer.accountTitle")}</h1>
      <Card className="divide-y divide-border overflow-hidden">
        <Link
          href="/orders"
          className="flex min-h-14 items-center gap-3 px-4 text-label transition-colors hover:bg-bg focus-visible:-outline-offset-2"
        >
          <ReceiptText className="size-5 text-text-secondary" aria-hidden />
          <span className="flex-1">{t("customer.myOrders")}</span>
          <ChevronRight className="size-4 text-text-secondary" aria-hidden />
        </Link>
        {/* The controls have their own hidden labels: these are for the eye. */}
        <div className="flex min-h-14 items-center justify-between gap-3 px-4 py-2 text-label">
          <span aria-hidden>{t("language.label")}</span>
          <LanguageSwitcher />
        </div>
        <div className="flex min-h-14 items-center justify-between gap-3 px-4 py-2 text-label">
          <span aria-hidden>{t("theme.label")}</span>
          <ThemeToggle initial={theme} />
        </div>
      </Card>
      <div className="-ml-3">
        <SignOutButton loginPath={authConfig.loginPath} />
      </div>
    </section>
  );
}
