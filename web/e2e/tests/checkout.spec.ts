// SRS 3.2, the main path: browse -> add to cart (signed out) -> sign in with the
// dev OTP (the cart is merged) -> checkout -> fake payment -> the tracking page
// shows payment_confirmed.
import { expect, test } from "@playwright/test";

import { DEV_OTP, DEV_PHONE, emptyDevCustomerCart, openMerchantWithProduct } from "./api";

test("browse, add to cart, sign in, check out, pay and track", async ({ page, request }) => {
  const target = await openMerchantWithProduct(request);
  test.skip(target === null, "No seeded merchant is open now (opening hours, Africa/Addis_Ababa).");
  if (target === null) return;
  const { merchant, product } = target;
  await emptyDevCustomerCart(request);

  // Browse: home -> merchant -> product options dialog -> add.
  await page.goto("/");
  await page.getByRole("link", { name: new RegExp(merchant.name) }).first().click();
  await expect(page.getByRole("heading", { level: 1, name: merchant.name })).toBeVisible();
  await page.getByRole("link", { name: new RegExp(escape(product.name)) }).first().click();
  const dialog = page.getByRole("dialog", { name: product.name });
  await dialog.getByTestId("add-to-cart").click();
  await expect(dialog).toBeHidden();
  await expect(page.getByTestId("cart-button")).toHaveAccessibleName(/1 item/);

  // The cart works signed out; checking out asks to sign in, in a dialog.
  await page.getByTestId("cart-button").click();
  await expect(page.getByTestId("cart-line")).toHaveCount(1);
  await page.getByTestId("go-to-checkout").click();
  const login = page.getByRole("dialog", { name: "Sign in" });
  await login.getByLabel("Phone number").fill(DEV_PHONE);
  await login.getByRole("button", { name: "Send code" }).click();
  // Another run less than 60 s ago: wait out the resend cooldown once.
  const code = login.getByLabel("6-digit code");
  const limited = login.getByRole("alert").filter({ hasText: /Try again in \d+ s/ });
  await expect(code.or(limited)).toBeVisible();
  if (await limited.isVisible()) {
    const seconds = Number(/(\d+) s/.exec((await limited.textContent()) ?? "")?.[1] ?? 60);
    test.setTimeout(test.info().timeout + seconds * 1000);
    await page.waitForTimeout((seconds + 1) * 1000);
    await login.getByRole("button", { name: "Send code" }).click();
  }
  await code.fill(DEV_OTP);
  await login.getByRole("button", { name: "Verify" }).click();

  // Checkout: the merged cart is quoted for the saved address (or a new one).
  await expect(page).toHaveURL(/\/checkout$/);
  const addressText = page.getByLabel("Address", { exact: true });
  if (await addressText.isVisible().catch(() => false)) {
    await addressText.fill("Kebele 04, near Adama Stadium");
    await page.getByRole("button", { name: "Save address" }).click();
  }
  await expect(page.getByTestId("quote")).toBeVisible();
  await expect(page.getByTestId("quote")).toContainText("Total");
  await page.getByTestId("place-order").click();

  // The fake provider's page on the API.
  await page.waitForURL(/\/payments\/fake\//);
  await page.getByRole("button", { name: "Success" }).click();
  await expect(page.getByText("Payment status:")).toContainText("succeeded");
  const back = page.getByRole("link", { name: "Back to the app" });
  if (await back.isVisible().catch(() => false)) await back.click();
  else await page.goto("/checkout/return"); // PAYMENT_RETURN_URL not set on this API

  // The return page polls the payment; it never reads the URL.
  await expect(page.getByTestId("payment-result")).toHaveAttribute("data-status", "succeeded");
  await page.getByTestId("track-order").first().click();
  await expect(page).toHaveURL(/\/orders\/[0-9a-f-]{36}$/);
  await expect(page.getByTestId("order-status")).toHaveAttribute("data-status", "payment_confirmed");
  // The socket opened with a one-time ticket (polling would say "Reconnecting…").
  await expect(page.getByText("Live updates")).toBeVisible();
});

function escape(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}
