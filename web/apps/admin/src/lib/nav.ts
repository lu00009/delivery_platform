import {
  Bike,
  ChartColumn,
  ClipboardList,
  Landmark,
  LayoutDashboard,
  type LucideIcon,
  Map as MapIcon,
  MapPinned,
  MessageSquareWarning,
  Package,
  ScrollText,
  Settings,
  ShieldUser,
  Shapes,
  Store,
  TicketPercent,
  Users,
  Wallet,
} from "lucide-react";

import type messages from "../../messages/en.json";

import type { Permission } from "./permissions";

/** A key of the `nav` messages (add the label there too). */
export type NavLabel = Exclude<keyof (typeof messages)["nav"], "label" | "group">;
export type NavGroup = "work" | "people" | "money" | "setup";

export interface NavItem {
  href: string;
  label: NavLabel;
  icon: LucideIcon;
  group: NavGroup;
  /** Shown only to admins holding it. */
  permission: Permission;
}

/**
 * The admin sidebar, in order. Each section is listed only for admins whose
 * role holds its permission. Add new sections here (one entry each); the
 * groups show in the order of NAV_GROUPS.
 */
export const NAV_GROUPS: NavGroup[] = ["work", "people", "money", "setup"];

export const NAV_ITEMS: NavItem[] = [
  { href: "/", label: "overview", icon: LayoutDashboard, group: "work", permission: "overview.view" },
  { href: "/orders", label: "orders", icon: ClipboardList, group: "work", permission: "orders.view" },
  { href: "/parcels", label: "parcels", icon: Package, group: "work", permission: "orders.view" },
  { href: "/live-map", label: "liveMap", icon: MapIcon, group: "work", permission: "orders.view" },
  { href: "/complaints", label: "complaints", icon: MessageSquareWarning, group: "work", permission: "complaints.manage" },
  { href: "/merchants", label: "merchants", icon: Store, group: "people", permission: "merchants.view" },
  { href: "/couriers", label: "couriers", icon: Bike, group: "people", permission: "couriers.view" },
  { href: "/customers", label: "customers", icon: Users, group: "people", permission: "customers.view" },
  { href: "/finance", label: "finance", icon: Wallet, group: "money", permission: "finance.view" },
  { href: "/reports", label: "reports", icon: ChartColumn, group: "money", permission: "reports.view" },
  { href: "/promo-codes", label: "promoCodes", icon: TicketPercent, group: "money", permission: "settings.edit" },
  { href: "/categories", label: "categories", icon: Shapes, group: "setup", permission: "settings.edit" },
  { href: "/zones", label: "zones", icon: MapPinned, group: "setup", permission: "settings.edit" },
  { href: "/landmarks", label: "landmarks", icon: Landmark, group: "setup", permission: "settings.edit" },
  { href: "/settings", label: "settings", icon: Settings, group: "setup", permission: "settings.edit" },
  { href: "/admins", label: "admins", icon: ShieldUser, group: "setup", permission: "admins.manage" },
  { href: "/audit-logs", label: "auditLog", icon: ScrollText, group: "setup", permission: "audit.view" },
];

/** The nav entry a path belongs to (the longest matching prefix). */
export function activeNavItem(pathname: string): NavItem | undefined {
  return [...NAV_ITEMS]
    .sort((a, b) => b.href.length - a.href.length)
    .find((item) =>
      item.href === "/" ? pathname === "/" : pathname === item.href || pathname.startsWith(`${item.href}/`),
    );
}
