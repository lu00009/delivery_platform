import { describe, expect, it } from "vitest";

import type { OwnerMerchant, StaffMerchant } from "./merchant";
import { homeHref, navItems, pathAllowed } from "./nav";

const owner = (status: OwnerMerchant["status"]) => ({ view: "owner", status }) as OwnerMerchant;
const staff = { view: "staff" } as StaffMerchant;

describe("navigation by role and status", () => {
  it("sends an owner without a store to the registration", () => {
    expect(homeHref(null)).toBe("/register");
    expect(pathAllowed("/register", null)).toBe(true);
    expect(pathAllowed("/orders", null)).toBe(false);
  });

  it("keeps an unapproved owner on the status, menu and settings", () => {
    expect(navItems(owner("submitted")).map((i) => i.key)).toEqual(["status", "menu", "settings"]);
    expect(homeHref(owner("submitted"))).toBe("/status");
    expect(pathAllowed("/orders", owner("submitted"))).toBe(false);
    expect(pathAllowed("/register", owner("submitted"))).toBe(false);
    expect(pathAllowed("/register", owner("rejected"))).toBe(true);
  });

  it("gives an approved owner everything", () => {
    expect(navItems(owner("approved")).map((i) => i.key)).toEqual(["orders", "menu", "earnings", "reports", "settings"]);
    expect(pathAllowed("/menu/products/new", owner("approved"))).toBe(true);
  });

  it("limits staff to orders and the menu", () => {
    expect(navItems(staff).map((i) => i.key)).toEqual(["orders", "menu"]);
    expect(pathAllowed("/settings", staff)).toBe(false);
    expect(pathAllowed("/reports", staff)).toBe(false);
    expect(pathAllowed("/earnings", staff)).toBe(false);
    expect(homeHref(staff)).toBe("/orders");
  });
});
