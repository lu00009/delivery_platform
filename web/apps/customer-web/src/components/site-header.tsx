import { cn } from "@adamago/ui/lib/cn";
import { IconButton } from "@adamago/ui/components/icon-button";
import { LanguageSwitcher } from "@adamago/ui/app/language-switcher";
import { Search } from "lucide-react";
import Link from "next/link";
import { getTranslations } from "next-intl/server";

import { AddressButton } from "./address-picker";
import { CONTAINER } from "./container";
import { AccountButton, CartButton } from "./header-actions";
import { SearchBox } from "./search-box";

/** The shop header: logo, delivery location, search, cart, account. Cache-safe (no cookies read). */
export async function SiteHeader({ search = true }: { search?: boolean }) {
  const t = await getTranslations();
  return (
    <header className="sticky top-0 z-10 border-b border-border bg-surface">
      <div className={cn(CONTAINER, "flex h-16 items-center sm:gap-3")}>
        <Link href="/" className="shrink-0 font-display text-title text-text sm:text-h1">
          {t("customer.title")}
        </Link>
        <div className={cn("ml-1 min-w-0 flex-1 sm:ml-4", search && "md:max-w-60")}>
          <AddressButton />
        </div>
        {search ? (
          <>
            <SearchBox className="hidden min-w-0 flex-1 md:flex" />
            <span className="md:hidden">
              <IconButton asChild label={t("search.title")}>
                <Link href="/search">
                  <Search aria-hidden />
                </Link>
              </IconButton>
            </span>
          </>
        ) : null}
        <CartButton />
        {/* On phones the icon, not its larger touch area, ends at the page margin. */}
        <span className="-mr-3 sm:mr-0">
          <AccountButton />
        </span>
      </div>
    </header>
  );
}

export async function SiteFooter() {
  const t = await getTranslations("customer");
  return (
    <footer className="mt-12 border-t border-border bg-surface">
      <div className={cn(CONTAINER, "flex flex-wrap items-center justify-between gap-4 py-6")}>
        <div className="flex flex-col gap-1">
          <span className="font-display text-title">{t("title")}</span>
          <span className="text-body-sm text-text-secondary">{t("tagline")}</span>
        </div>
        <LanguageSwitcher />
      </div>
    </footer>
  );
}
