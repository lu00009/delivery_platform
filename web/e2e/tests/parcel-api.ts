// API setup for the parcel flows: a paid parcel picked up by a seeded courier.
import type { APIRequestContext } from "@playwright/test";

import { API_URL } from "../playwright.config";
import { DEV_OTP, DEV_PHONE } from "./api";

// The dev seed's couriers (backend/app/db/seed.py), both near central Adama.
const COURIER_PHONES = ["+251900000201", "+251900000202"];
const PICKUP = { latitude: 8.5414, longitude: 39.2689 };
const DROPOFF = { latitude: 8.5520, longitude: 39.2750 };
// A 1×1 transparent PNG: the courier's photo of the parcel at pickup.
const PHOTO = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAAC0lEQVR42mNgAAIAAAUAAen63NgAAAAASUVORK5CYII=",
  "base64",
);
const OFFER_WAIT_MS = 60_000;
const POLL_MS = 2_000;

interface Response {
  ok(): boolean;
  status(): number;
  json(): Promise<unknown>;
  text(): Promise<string>;
  url(): string;
}

async function json<T>(response: Response): Promise<T> {
  if (!response.ok()) {
    throw new Error(`${response.url()} answered ${String(response.status())}: ${await response.text()}`);
  }
  return (await response.json()) as T;
}

const bearer = (token: string) => ({ authorization: `Bearer ${token}` });
const key = () => crypto.randomUUID();

async function signIn(request: APIRequestContext, phone: string, code: string, role: string): Promise<string> {
  const tokens = await json<{ access_token: string }>(
    await request.post(`${API_URL}/api/v1/auth/otp/verify`, { data: { phone, code, role_hint: role } }),
  );
  return tokens.access_token;
}

/** The dev customer's token (ENV=dev accepts the fixed code for this phone). */
export function signInSender(request: APIRequestContext): Promise<string> {
  return signIn(request, `+251${DEV_PHONE.slice(1)}`, DEV_OTP, "customer");
}

/** Longest resend cooldown worth waiting out (another run less than a minute ago). */
const MAX_COOLDOWN_S = 70;

/**
 * Tokens of the seeded couriers, or null when the API does not return OTP codes
 * (OTP_SHOW_CODE=false) or refuses a code for longer than a resend cooldown.
 * `onWait` is told before waiting out a cooldown (to extend the test's timeout).
 */
export async function signInCouriers(
  request: APIRequestContext,
  onWait: (seconds: number) => void,
): Promise<string[] | null> {
  const tokens: string[] = [];
  for (const phone of COURIER_PHONES) {
    let sent = await request.post(`${API_URL}/api/v1/auth/otp/request`, { data: { phone, purpose: "login" } });
    if (sent.status() === 429) {
      const body = (await sent.json()) as { error?: { details?: { retry_after?: number } } };
      const seconds = body.error?.details?.retry_after ?? MAX_COOLDOWN_S + 1;
      if (seconds > MAX_COOLDOWN_S) return null;
      onWait(seconds + 1);
      await new Promise((resolve) => setTimeout(resolve, (seconds + 1) * 1000));
      sent = await request.post(`${API_URL}/api/v1/auth/otp/request`, { data: { phone, purpose: "login" } });
    }
    if (!sent.ok()) return null;
    const { test_code: code } = (await sent.json()) as { test_code?: string | null };
    if (!code) return null;
    tokens.push(await signIn(request, phone, code, "courier"));
  }
  return tokens;
}

/** A paid small parcel from the dev customer, searching for a courier. */
export async function paidParcel(request: APIRequestContext, sender: string): Promise<{ id: string; shortCode: string }> {
  const quote = await json<{ quote_id: string }>(
    await request.post(`${API_URL}/api/v1/parcels/quote`, {
      headers: bearer(sender),
      data: { pickup: PICKUP, dropoff: DROPOFF, size: "small" },
    }),
  );
  const parcel = await json<{ id: string; short_code: string }>(
    await request.post(`${API_URL}/api/v1/parcels`, {
      headers: { ...bearer(sender), "Idempotency-Key": key() },
      data: {
        quote_id: quote.quote_id,
        pickup: {
          address_text: "Kebele 04, near Adama Stadium",
          landmark: null,
          instructions: null,
          contact_name: "Dev Customer",
          contact_phone: DEV_PHONE,
        },
        dropoff: {
          address_text: "Bole area, house 7",
          landmark: null,
          instructions: null,
          recipient_name: "E2E Recipient",
          recipient_phone: "0911000002",
        },
        description: "E2E: two books",
        declared_value_santim: 50_000,
        photo_keys: [],
        prohibited_items_confirmed: true,
      },
    }),
  );
  const payment = await json<{ tx_ref: string }>(
    await request.post(`${API_URL}/api/v1/payments/initiate`, {
      headers: { ...bearer(sender), "Idempotency-Key": key() },
      data: { parcel_id: parcel.id },
    }),
  );
  // The fake provider's "Success" button, as the payment page would post it.
  const paid = await request.post(`${API_URL}/api/v1/payments/fake/${payment.tx_ref}/success`);
  if (!paid.ok()) throw new Error(`fake payment answered ${String(paid.status())}`);
  return { id: parcel.id, shortCode: parcel.short_code };
}

/**
 * Puts the couriers online at the pickup point and waits for the dispatch
 * worker to offer them the parcel; the one offered accepts. Its token, or null
 * when no offer came (no worker running, couriers busy with other work).
 */
export async function acceptedByACourier(
  request: APIRequestContext,
  couriers: string[],
  parcelId: string,
): Promise<string | null> {
  for (const token of couriers) {
    await request.post(`${API_URL}/api/v1/courier/online`, { headers: bearer(token) });
    await request.post(`${API_URL}/api/v1/courier/location`, {
      headers: bearer(token),
      data: { lat: PICKUP.latitude, lng: PICKUP.longitude, accuracy_m: 10, recorded_at: new Date().toISOString() },
    });
  }
  const deadline = Date.now() + OFFER_WAIT_MS;
  while (Date.now() < deadline) {
    for (const token of couriers) {
      const current = await request.get(`${API_URL}/api/v1/courier/parcel-offers/current`, { headers: bearer(token) });
      if (current.status() !== 200) continue;
      const { offer } = (await current.json()) as { offer: { id: string; parcel_id: string } | null };
      if (offer?.parcel_id !== parcelId) continue;
      await json(await request.post(`${API_URL}/api/v1/courier/parcel-offers/${offer.id}/accept`, { headers: bearer(token) }));
      return token;
    }
    await new Promise((resolve) => setTimeout(resolve, POLL_MS));
  }
  return null;
}

/** The courier arrives, photographs the parcel and enters the sender's pickup code. */
export async function pickUp(request: APIRequestContext, sender: string, courier: string, parcelId: string): Promise<void> {
  const base = `${API_URL}/api/v1/courier/parcels/${parcelId}`;
  await json(await request.post(`${base}/arrived-at-pickup`, { headers: bearer(courier) }));
  const upload = await json<{ upload_url: string; object_key: string; headers: Record<string, string> }>(
    await request.post(`${API_URL}/api/v1/uploads/presign`, {
      headers: bearer(courier),
      data: { purpose: "parcel_courier_photo", content_type: "image/png", size: PHOTO.length },
    }),
  );
  const put = await request.put(upload.upload_url, { headers: upload.headers, data: PHOTO });
  if (!put.ok()) throw new Error(`photo upload answered ${String(put.status())}`);
  await json(
    await request.post(`${API_URL}/api/v1/uploads/confirm`, {
      headers: bearer(courier),
      data: { object_key: upload.object_key },
    }),
  );
  const view = await json<{ pickup_code: string | null }>(
    await request.get(`${API_URL}/api/v1/parcels/${parcelId}`, { headers: bearer(sender) }),
  );
  if (!view.pickup_code) throw new Error("the sender sees no pickup code");
  await json(
    await request.post(`${base}/picked-up`, {
      headers: bearer(courier),
      data: { pickup_code: view.pickup_code, photo_key: upload.object_key },
    }),
  );
}

/** What the sender sees of the parcel: its status and, during a return, the return code. */
export function senderView(
  request: APIRequestContext,
  sender: string,
  parcelId: string,
): Promise<{ status: string; return_code: string | null }> {
  return request
    .get(`${API_URL}/api/v1/parcels/${parcelId}`, { headers: bearer(sender) })
    .then((response) => json<{ status: string; return_code: string | null }>(response));
}

/** The courier brings a returning parcel back and enters the sender's return code: `returned`. */
export async function bringBack(
  request: APIRequestContext,
  courier: string,
  parcelId: string,
  returnCode: string,
): Promise<{ status: string }> {
  const base = `${API_URL}/api/v1/courier/parcels/${parcelId}`;
  await json(await request.post(`${base}/arrived-at-dropoff`, { headers: bearer(courier) }));
  return json<{ status: string }>(
    await request.post(`${base}/deliver`, { headers: bearer(courier), data: { delivery_code: returnCode } }),
  );
}
