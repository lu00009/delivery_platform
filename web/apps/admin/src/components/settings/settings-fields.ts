import type { Schemas } from "@adamago/api-client";

type Values = Schemas["PlatformSettingsValues"];
export type FieldName = keyof Values;

/**
 * How a setting is edited: etb (stored as santim), percent (stored as basis
 * points), km (2 decimals), seconds, bool. Limits are in the edited unit and
 * mirror the API's (platform_settings/schemas.py); the API checks them again.
 */
type Kind = "etb" | "percent" | "km" | "seconds" | "bool";

export interface SettingField {
  name: FieldName;
  group: Group;
  kind: Kind;
  limits: { min: number; max: number; minExclusive?: boolean };
}

export const GROUPS = ["fees", "dispatch", "orders"] as const;
type Group = (typeof GROUPS)[number];

const MAX_FEE_ETB = 1_000;

export const FIELDS: SettingField[] = [
  { name: "commission_rate_bps", group: "fees", kind: "percent", limits: { min: 0, max: 50 } },
  { name: "courier_share_bps", group: "fees", kind: "percent", limits: { min: 0, max: 100 } },
  { name: "service_fee_santim", group: "fees", kind: "etb", limits: { min: 0, max: MAX_FEE_ETB } },
  { name: "delivery_base_fee_santim", group: "fees", kind: "etb", limits: { min: 0, max: MAX_FEE_ETB } },
  { name: "delivery_base_km", group: "fees", kind: "km", limits: { min: 0, max: 50 } },
  { name: "delivery_per_km_santim", group: "fees", kind: "etb", limits: { min: 0, max: MAX_FEE_ETB } },
  { name: "delivery_max_fee_santim", group: "fees", kind: "etb", limits: { min: 0, max: MAX_FEE_ETB } },
  { name: "merchant_accept_timeout_sec", group: "dispatch", kind: "seconds", limits: { min: 30, max: 3600 } },
  { name: "courier_offer_timeout_sec", group: "dispatch", kind: "seconds", limits: { min: 10, max: 600 } },
  {
    name: "max_delivery_distance_km",
    group: "dispatch",
    kind: "km",
    limits: { min: 0, max: 100, minExclusive: true },
  },
  { name: "min_order_santim", group: "orders", kind: "etb", limits: { min: 0, max: 10_000 } },
  { name: "allow_prescription_products", group: "orders", kind: "bool", limits: { min: 0, max: 1 } },
];

/** The form's text for each setting, in the edited unit. */
export type Draft = Record<FieldName, string>;

const TWO_DECIMALS = /^(\d{1,9})(?:\.(\d{1,2}))?$/;
const WHOLE = /^\d{1,9}$/;

/** "12.5" -> 1250 hundredths, exactly (no floating point); null if not a number with ≤ 2 decimals. */
export function parseHundredths(text: string): number | null {
  const match = TWO_DECIMALS.exec(text.trim());
  if (!match) return null;
  const [, whole = "0", fraction = ""] = match;
  return Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
}

/** 1250 hundredths -> "12.5" (trailing zeros dropped). */
export function formatHundredths(value: number): string {
  const whole = Math.trunc(value / 100);
  const fraction = String(value % 100).padStart(2, "0").replace(/0+$/, "");
  return fraction ? `${whole}.${fraction}` : String(whole);
}

export function toDraft(values: Values): Draft {
  const draft = {} as Draft;
  for (const field of FIELDS) {
    const raw = values[field.name];
    switch (field.kind) {
      case "bool":
        draft[field.name] = String(raw);
        break;
      case "seconds":
        draft[field.name] = String(raw);
        break;
      case "km":
        // The API sends km as a number with at most 2 decimals.
        draft[field.name] = formatHundredths(Math.round(Number(raw) * 100));
        break;
      default:
        // etb (santim) and percent (bps) are both hundredths of the edited unit.
        draft[field.name] = formatHundredths(Number(raw));
    }
  }
  return draft;
}

/** Each invalid field's error key (`error.<key>` message, with the field's limits). */
export function validate(draft: Draft): Partial<Record<FieldName, "invalid" | "range" | "maxBelowBase">> {
  const errors: Partial<Record<FieldName, "invalid" | "range" | "maxBelowBase">> = {};
  for (const field of FIELDS) {
    if (field.kind === "bool") continue;
    const text = draft[field.name];
    const hundredths = field.kind === "seconds" ? (WHOLE.test(text.trim()) ? Number(text) * 100 : null) : parseHundredths(text);
    if (hundredths === null) {
      errors[field.name] = "invalid";
      continue;
    }
    const { min, max, minExclusive } = field.limits;
    const tooLow = minExclusive ? hundredths <= min * 100 : hundredths < min * 100;
    if (tooLow || hundredths > max * 100) errors[field.name] = "range";
  }
  if (!errors.delivery_max_fee_santim && !errors.delivery_base_fee_santim) {
    const base = parseHundredths(draft.delivery_base_fee_santim) ?? 0;
    const maxFee = parseHundredths(draft.delivery_max_fee_santim) ?? 0;
    if (maxFee < base) errors.delivery_max_fee_santim = "maxBelowBase";
  }
  return errors;
}

/** The PUT body from a valid draft. */
export function fromDraft(draft: Draft): Values {
  const hundredths = (name: FieldName) => parseHundredths(draft[name]) ?? 0;
  return {
    commission_rate_bps: hundredths("commission_rate_bps"),
    courier_share_bps: hundredths("courier_share_bps"),
    service_fee_santim: hundredths("service_fee_santim"),
    delivery_base_fee_santim: hundredths("delivery_base_fee_santim"),
    delivery_per_km_santim: hundredths("delivery_per_km_santim"),
    delivery_max_fee_santim: hundredths("delivery_max_fee_santim"),
    min_order_santim: hundredths("min_order_santim"),
    // km: a decimal string, so the API's Decimal gets exactly what was typed.
    delivery_base_km: formatHundredths(hundredths("delivery_base_km")),
    max_delivery_distance_km: formatHundredths(hundredths("max_delivery_distance_km")),
    merchant_accept_timeout_sec: Number(draft.merchant_accept_timeout_sec.trim()),
    courier_offer_timeout_sec: Number(draft.courier_offer_timeout_sec.trim()),
    allow_prescription_products: draft.allow_prescription_products === "true",
  };
}
