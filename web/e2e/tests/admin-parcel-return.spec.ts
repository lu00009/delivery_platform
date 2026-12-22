// AdamaGo Send, admin side: a picked-up parcel is sent back to the sender from
// the admin dashboard. The parcel is set up through the API (sender pays with
// the fake provider, a seeded courier accepts and picks it up); the admin finds
// it, starts the return with a reason, and the sender gets a return code the
// courier enters back at the sender.
import { expect, test } from "@playwright/test";

import { ADMIN_URL } from "../playwright.config";
import {
  acceptedByACourier,
  bringBack,
  paidParcel,
  pickUp,
  senderView,
  signInCouriers,
  signInSender,
} from "./parcel-api";

const ADMIN_EMAIL = process.env.E2E_ADMIN_EMAIL;
const ADMIN_PASSWORD = process.env.E2E_ADMIN_PASSWORD;

test("an admin returns a picked-up parcel to the sender", async ({ page, request }) => {
  test.skip(!ADMIN_EMAIL || !ADMIN_PASSWORD, "Set E2E_ADMIN_EMAIL and E2E_ADMIN_PASSWORD (an admin with orders.manage).");
  const couriers = await signInCouriers(request, (seconds) => {
    test.setTimeout(test.info().timeout + seconds * 1000);
  });
  test.skip(couriers === null, "The API does not return OTP codes (OTP_SHOW_CODE=false) or the hourly code limit is reached.");
  if (couriers === null || !ADMIN_EMAIL || !ADMIN_PASSWORD) return;

  // Sign in to the admin dashboard; parcels must be on (Settings → Parcels).
  await page.goto(`${ADMIN_URL}/login`);
  await page.getByLabel("Email").fill(ADMIN_EMAIL);
  await page.getByLabel("Password").fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).not.toHaveURL(/\/login/);
  await page.goto(`${ADMIN_URL}/settings`);
  const parcelSettings = page.getByRole("form", { name: "Parcels (AdamaGo Send)" });
  const enabled = parcelSettings.getByRole("checkbox", { name: /Parcels enabled/ });
  if (!(await enabled.isChecked())) {
    await enabled.check();
    await parcelSettings.getByRole("button", { name: "Save parcel settings" }).click();
    await page.getByRole("dialog", { name: "Save these parcel settings?" }).getByRole("button", { name: "Save as new version" }).click();
    await expect(page.getByText(/Settings saved as version \d+/)).toBeVisible();
  }

  const sender = await signInSender(request);
  const parcel = await paidParcel(request, sender);
  const courier = await acceptedByACourier(request, couriers, parcel.id);
  test.skip(courier === null, "No seeded courier was offered the parcel (is the worker running? are they busy?).");
  if (courier === null) return;
  await pickUp(request, sender, courier, parcel.id);

  // Find the parcel by its code on the parcels page.
  await page.goto(`${ADMIN_URL}/parcels?tab=all`);
  await expect(page.getByRole("heading", { level: 1, name: "Parcels" })).toBeVisible();
  await page.getByLabel("Code").fill(parcel.shortCode);
  // The search is applied after a pause in typing: wait for it before clicking.
  await expect(page).toHaveURL(new RegExp(`short_code=${parcel.shortCode}`));
  await expect(page.getByRole("row")).toHaveCount(2); // the header and this parcel
  await page.getByRole("link", { name: parcel.shortCode }).click();
  await expect(page).toHaveURL(new RegExp(`/parcels/${parcel.id}$`));
  await expect(page.getByRole("heading", { level: 1, name: `Parcel ${parcel.shortCode}` })).toBeVisible();
  await expect(page.getByText("On the way").first()).toBeVisible();

  // Start the return: a reason is required.
  await page.getByRole("button", { name: "Return to sender" }).click();
  const dialog = page.getByRole("dialog", { name: `Return parcel ${parcel.shortCode} to the sender?` });
  await dialog.getByRole("button", { name: "Start the return" }).click();
  await expect(dialog.getByText("Enter a reason.")).toBeVisible();
  await dialog.getByLabel("Reason").fill("E2E: the recipient refused the parcel");
  await dialog.getByRole("button", { name: "Start the return" }).click();
  await expect(dialog).toBeHidden();

  // The detail shows the return; the timeline keeps the reason.
  await expect(page.getByText("Done: the parcel is updated.")).toBeVisible();
  await expect(page.getByText("Returning to sender").first()).toBeVisible();
  await expect(page.getByText("E2E: the recipient refused the parcel")).toBeVisible();
  await expect(page.getByText("Return fee (recorded, not charged)")).toBeVisible();
  await expect(page.getByRole("button", { name: "Return to sender" })).toBeHidden();

  // The sender now has a code to give the courier on the way back.
  const view = await senderView(request, sender, parcel.id);
  expect(view.status).toBe("returning");
  expect(view.return_code).toMatch(/^\d{4}$/);

  // The same courier brings it back with that code (and is free for the next run).
  const back = await bringBack(request, courier, parcel.id, view.return_code ?? "");
  expect(back.status).toBe("returned");
  await page.reload();
  await expect(page.getByText("Returned").first()).toBeVisible();
});
