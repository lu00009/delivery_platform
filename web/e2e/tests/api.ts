// Direct API calls for test setup: pick an open merchant, start from an empty cart.
import type { APIRequestContext } from "@playwright/test";

import { API_URL } from "../playwright.config";

// The dev seed's customer and the fake SMS adapter's fixed code (backend/app/db/seed.py).
export const DEV_PHONE = "0900000000";
export const DEV_OTP = "000000";
const ADAMA = { lat: 8.5414, lng: 39.2689 };

interface MerchantCard {
  slug: string | null;
  id: string;
  name: string;
}
interface Product {
  id: string;
  name: string;
  option_groups: { required: boolean }[];
}
interface MerchantDetail {
  sections: { products: Product[] }[];
}

async function json<T>(response: { ok(): boolean; status(): number; json(): Promise<unknown>; url(): string }): Promise<T> {
  if (!response.ok()) throw new Error(`${response.url()} answered ${String(response.status())}`);
  return (await response.json()) as T;
}

/** An open merchant near central Adama and one product without required options, or null. */
export async function openMerchantWithProduct(
  request: APIRequestContext,
): Promise<{ merchant: MerchantCard; product: Product } | null> {
  const page = await json<{ items: MerchantCard[] }>(
    await request.get(`${API_URL}/api/v1/merchants`, { params: { ...ADAMA, open_now: true } }),
  );
  for (const merchant of page.items) {
    const detail = await json<MerchantDetail>(
      await request.get(`${API_URL}/api/v1/merchants/${merchant.slug ?? merchant.id}`),
    );
    const product = detail.sections
      .flatMap((s) => s.products)
      .find((p) => p.option_groups.every((g) => !g.required));
    if (product) return { merchant, product };
  }
  return null;
}

/**
 * Signs the dev customer in and empties their server cart. With ENV=dev the
 * API accepts the fixed code for this phone without a request, so the UI's
 * own code request later is not held back by the resend cooldown.
 */
export async function emptyDevCustomerCart(request: APIRequestContext): Promise<void> {
  const phone = `+251${DEV_PHONE.slice(1)}`;
  const tokens = await json<{ access_token: string }>(
    await request.post(`${API_URL}/api/v1/auth/otp/verify`, { data: { phone, code: DEV_OTP, role_hint: "customer" } }),
  );
  const cleared = await request.delete(`${API_URL}/api/v1/cart`, {
    headers: { authorization: `Bearer ${tokens.access_token}` },
  });
  if (!cleared.ok()) throw new Error(`DELETE /cart answered ${String(cleared.status())}`);
}
