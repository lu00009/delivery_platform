"use client";

import { AppShell } from "@adamago/ui/app/app-shell";
import { usePathname } from "next/navigation";
import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { activeNavItem, NAV_GROUPS, NAV_ITEMS } from "@/lib/nav";
import { usePermissions } from "@/lib/permissions";

/** The dashboard frame, listing the sections the admin's role allows. */
export function AdminShell({ brand, controls, children }: { brand: string; controls: ReactNode; children: ReactNode }) {
  const t = useTranslations("nav");
  const pathname = usePathname();
  const { can } = usePermissions();
  const active = activeNavItem(pathname);

  const nav = NAV_GROUPS.map((group) => ({
    label: t(`group.${group}`),
    items: NAV_ITEMS.filter((item) => item.group === group && can(item.permission)).map((item) => ({
      href: item.href,
      label: t(item.label),
      icon: item.icon,
      active: item === active,
    })),
  }));

  return (
    <AppShell brand={brand} navLabel={t("label")} nav={nav} controls={controls}>
      {children}
    </AppShell>
  );
}
