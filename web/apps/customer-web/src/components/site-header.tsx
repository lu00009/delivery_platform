import { IconButton } from "@adamago/ui/components/icon-button";
import { LanguageSwitcher } from "@adamago/ui/app/language-switcher";
import { Search } from "lucide-react";
import Link from "next/link";
import { getTranslations } from "next-intl/server";

import { AddressButton } from "./address-picker";
import { AccountButton, CartButton } from "./header-actions";

/** The shop header: logo, delivery location, search, cart, account. Cache-safe (no cookies read). */
export async function SiteHeader() {
  const t = await getTranslations();
  return (
    <header className="sticky top-0 z-10 border-b border-border bg-surface">
      <div className="mx-auto flex w-full max-w-5xl items-center gap-1 px-2 py-1.5 sm:gap-2 sm:px-4">
        <Link href="/" className="shrink-0 px-1 font-display text-label text-text sm:text-title">
          {t("customer.title")}
        </Link>
        <div className="min-w-0 flex-1">
          <AddressButton />
        </div>
        <IconButton asChild label={t("search.title")}>
          <Link href="/search">
            <Search aria-hidden />
          </Link>
        </IconButton>
        <CartButton />
        <AccountButton />
      </div>
    </header>
  );
}

export async function SiteFooter() {
  const t = await getTranslations("customer");
  return (
    <footer className="mt-12 border-t border-border">
      <div className="mx-auto flex w-full max-w-5xl flex-wrap items-center justify-between gap-4 px-4 py-6 text-body-sm text-text-secondary">
        <span>{t("tagline")}</span>
        <LanguageSwitcher />
      </div>
    </footer>
  );
}
