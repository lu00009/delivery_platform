"use client";

import { cn } from "@adamago/ui/lib/cn";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useTranslations } from "next-intl";

import { activeNavItem, NAV_ITEMS } from "@/lib/nav";
import { usePermissions } from "@/lib/permissions";

/** The sections the admin's role allows, the current one highlighted. */
export function SidebarNav() {
  const t = useTranslations("nav");
  const pathname = usePathname();
  const { can } = usePermissions();
  const active = activeNavItem(pathname);
  const items = NAV_ITEMS.filter((item) => can(item.permission));

  return (
    <nav aria-label={t("label")} className="md:w-56 md:shrink-0">
      <ul className="flex gap-1 overflow-x-auto md:flex-col">
        {items.map((item) => (
          <li key={item.href}>
            <Link
              href={item.href}
              aria-current={item === active ? "page" : undefined}
              className={cn(
                "block whitespace-nowrap rounded-input px-3 py-2 text-body-sm",
                item === active ? "bg-primary-soft font-semibold text-on-primary-soft" : "text-text-secondary hover:bg-surface-2 hover:text-text",
              )}
            >
              {t(item.label)}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
