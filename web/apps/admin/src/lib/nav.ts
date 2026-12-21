import type messages from "../../messages/en.json";

import type { Permission } from "./permissions";

/** A key of the `nav` messages (add the label there too). */
export type NavLabel = Exclude<keyof (typeof messages)["nav"], "label">;

export interface NavItem {
  href: string;
  label: NavLabel;
  /** Shown only to admins holding it. */
  permission: Permission;
}

/**
 * The admin sidebar, in order. Each section is listed only for admins whose
 * role holds its permission. Add new sections here (one entry each).
 */
export const NAV_ITEMS: NavItem[] = [
  { href: "/", label: "overview", permission: "overview.view" },
  { href: "/merchants", label: "merchants", permission: "merchants.view" },
  { href: "/couriers", label: "couriers", permission: "couriers.view" },
  { href: "/customers", label: "customers", permission: "customers.view" },
  { href: "/orders", label: "orders", permission: "orders.view" },
  { href: "/parcels", label: "parcels", permission: "orders.view" },
  { href: "/live-map", label: "liveMap", permission: "orders.view" },
  { href: "/complaints", label: "complaints", permission: "complaints.manage" },
  { href: "/finance", label: "finance", permission: "finance.view" },
  { href: "/reports", label: "reports", permission: "reports.view" },
  { href: "/settings", label: "settings", permission: "settings.edit" },
  { href: "/zones", label: "zones", permission: "settings.edit" },
  { href: "/categories", label: "categories", permission: "settings.edit" },
  { href: "/promo-codes", label: "promoCodes", permission: "settings.edit" },
  { href: "/admins", label: "admins", permission: "admins.manage" },
  { href: "/audit-logs", label: "auditLog", permission: "audit.view" },
];

/** The nav entry a path belongs to (the longest matching prefix). */
export function activeNavItem(pathname: string): NavItem | undefined {
  return [...NAV_ITEMS]
    .sort((a, b) => b.href.length - a.href.length)
    .find((item) =>
      item.href === "/" ? pathname === "/" : pathname === item.href || pathname.startsWith(`${item.href}/`),
    );
}
