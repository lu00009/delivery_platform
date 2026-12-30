import {
  BadgeCheck,
  ChartColumn,
  ClipboardList,
  type LucideIcon,
  Settings,
  Store,
  UtensilsCrossed,
  Wallet,
} from "lucide-react";

import type { MyMerchant } from "./merchant";

export type NavKey = "orders" | "menu" | "earnings" | "reports" | "settings" | "status" | "register";

export interface NavItem {
  key: NavKey;
  href: string;
  icon: LucideIcon;
}

const ITEMS: Record<NavKey, NavItem> = {
  orders: { key: "orders", href: "/orders", icon: ClipboardList },
  menu: { key: "menu", href: "/menu", icon: UtensilsCrossed },
  earnings: { key: "earnings", href: "/earnings", icon: Wallet },
  reports: { key: "reports", href: "/reports", icon: ChartColumn },
  settings: { key: "settings", href: "/settings", icon: Settings },
  status: { key: "status", href: "/status", icon: BadgeCheck },
  register: { key: "register", href: "/register", icon: Store },
};

/** Whether the merchant can take orders (owners see the status; staff work only for approved stores). */
export function isLive(merchant: MyMerchant): boolean {
  return merchant.view === "staff" || merchant.status === "approved" || merchant.status === "suspended";
}

/**
 * The sections someone may open. Staff: orders and the menu. Owners: the
 * registration until approved; then orders, menu, earnings, reports and settings.
 */
export function navItems(merchant: MyMerchant | null): NavItem[] {
  if (!merchant) return [ITEMS.register];
  if (merchant.view === "staff") return [ITEMS.orders, ITEMS.menu];
  if (!isLive(merchant)) return [ITEMS.status, ITEMS.menu, ITEMS.settings];
  const items = [ITEMS.orders, ITEMS.menu, ITEMS.earnings, ITEMS.reports, ITEMS.settings];
  return merchant.status === "suspended" ? [ITEMS.status, ...items] : items;
}

/** Where `/` goes. */
export function homeHref(merchant: MyMerchant | null): string {
  if (!merchant) return "/register";
  if (merchant.view === "owner" && !isLive(merchant)) return "/status";
  return "/orders";
}

/** Pages anyone signed in may see whatever the store's state. */
const OPEN_PATHS = ["/"];

/** Whether `pathname` is allowed; `register` also while the owner edits a draft or rejected store. */
export function pathAllowed(pathname: string, merchant: MyMerchant | null): boolean {
  if (OPEN_PATHS.includes(pathname)) return true;
  const allowed = navItems(merchant).map((item) => item.href);
  if (merchant?.view === "owner" && (merchant.status === "draft" || merchant.status === "rejected")) {
    allowed.push("/register");
  }
  return allowed.some((href) => pathname === href || pathname.startsWith(`${href}/`));
}
