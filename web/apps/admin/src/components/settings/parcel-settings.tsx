"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Card, CardContent, CardHeader, CardTitle } from "@adamago/ui/components/card";
import { Input } from "@adamago/ui/components/input";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { type SubmitEvent, useState } from "react";

import { Field, FormDialog } from "@/components/form-dialog";
import { api } from "@/lib/api";

import { formatHundredths, parseHundredths } from "./settings-fields";

type Settings = Schemas["PlatformSettingsOut"];
type Current = Settings["parcels"];
type Body = Schemas["ParcelSettingsValues-Input"];
type Size = Schemas["ParcelSize"];
type SizeField = keyof Schemas["ParcelSizePricing-Input"];

const SIZES: Size[] = ["envelope", "small", "medium", "large"];
const SIZE_FIELDS: SizeField[] = ["base_fee_santim", "base_km", "per_km_santim", "max_fee_santim"];

/** etb: santim; percent: bps; km: 2 decimals; minutes: whole. Limits mirror platform_settings/schemas.py. */
type Kind = "etb" | "percent" | "km" | "minutes";
interface ParcelField {
  name: string;
  kind: Kind;
  max: number;
}

const MAX_FEE_ETB = 1_000;
const SIZE_LIMITS: Record<SizeField, ParcelField> = {
  base_fee_santim: { name: "base_fee_santim", kind: "etb", max: MAX_FEE_ETB },
  base_km: { name: "base_km", kind: "km", max: 50 },
  per_km_santim: { name: "per_km_santim", kind: "etb", max: MAX_FEE_ETB },
  max_fee_santim: { name: "max_fee_santim", kind: "etb", max: MAX_FEE_ETB },
};
const GENERAL: ParcelField[] = [
  { name: "courier_share_bps", kind: "percent", max: 100 },
  { name: "on_foot_max_km", kind: "km", max: 100 },
  { name: "free_wait_min", kind: "minutes", max: 120 },
  { name: "wait_fee_per_min_santim", kind: "etb", max: MAX_FEE_ETB },
  { name: "cancellation_fee_santim", kind: "etb", max: MAX_FEE_ETB },
  { name: "return_fee_bps", kind: "percent", max: 100 },
  { name: "max_declared_value_santim", kind: "etb", max: 100_000 },
];
const ENABLED = "enabled";

/** Every field of the form: `enabled`, the general ones, and `<size>.<field>` per size. */
interface Entry {
  key: string;
  field: ParcelField;
  size?: Size;
}
const ENTRIES: Entry[] = [
  ...GENERAL.map((field) => ({ key: field.name, field })),
  ...SIZES.flatMap((size) => SIZE_FIELDS.map((name) => ({ key: `${size}.${name}`, field: SIZE_LIMITS[name], size }))),
];

type Draft = Record<string, string>;
type ErrorKey = "invalid" | "range" | "maxBelowBase";

function toText(field: ParcelField, raw: number | string): string {
  if (field.kind === "minutes") return String(raw);
  if (field.kind === "km") return formatHundredths(Math.round(Number(raw) * 100));
  return formatHundredths(Number(raw));
}

function toDraft(current: Current): Draft {
  const draft: Draft = { [ENABLED]: String(current.enabled) };
  for (const field of GENERAL) draft[field.name] = toText(field, current[field.name as keyof Current] as number | string);
  for (const size of SIZES) {
    for (const name of SIZE_FIELDS) draft[`${size}.${name}`] = toText(SIZE_LIMITS[name], current.sizes[size][name]);
  }
  return draft;
}

const WHOLE = /^\d{1,9}$/;

function hundredthsOf(field: ParcelField, text: string): number | null {
  if (field.kind === "minutes") return WHOLE.test(text.trim()) ? Number(text) * 100 : null;
  return parseHundredths(text);
}

function validate(draft: Draft): Record<string, ErrorKey> {
  const errors: Record<string, ErrorKey> = {};
  for (const { key, field } of ENTRIES) {
    const value = hundredthsOf(field, draft[key] ?? "");
    if (value === null) errors[key] = "invalid";
    else if (value > field.max * 100) errors[key] = "range";
  }
  for (const size of SIZES) {
    const base = `${size}.base_fee_santim`;
    const cap = `${size}.max_fee_santim`;
    if (errors[base] || errors[cap]) continue;
    if ((parseHundredths(draft[cap] ?? "") ?? 0) < (parseHundredths(draft[base] ?? "") ?? 0)) errors[cap] = "maxBelowBase";
  }
  return errors;
}

function fromDraft(draft: Draft): Body {
  const number = (key: string) => parseHundredths(draft[key] ?? "") ?? 0;
  const km = (key: string) => formatHundredths(number(key));
  const sizes = Object.fromEntries(
    SIZES.map((size) => [
      size,
      {
        base_fee_santim: number(`${size}.base_fee_santim`),
        base_km: km(`${size}.base_km`),
        per_km_santim: number(`${size}.per_km_santim`),
        max_fee_santim: number(`${size}.max_fee_santim`),
      },
    ]),
  ) as Body["sizes"];
  return {
    enabled: draft[ENABLED] === "true",
    sizes,
    on_foot_max_km: km("on_foot_max_km"),
    free_wait_min: Number((draft.free_wait_min ?? "0").trim()),
    wait_fee_per_min_santim: number("wait_fee_per_min_santim"),
    cancellation_fee_santim: number("cancellation_fee_santim"),
    return_fee_bps: number("return_fee_bps"),
    max_declared_value_santim: number("max_declared_value_santim"),
    courier_share_bps: number("courier_share_bps"),
  };
}

/** The AdamaGo Send settings: their own PUT, saved as a new settings version after confirming. */
export function ParcelSettings({ current, queryKey }: { current: Settings; queryKey: readonly unknown[] }) {
  const t = useTranslations("settings");
  const tp = useTranslations("parcelSettings");
  const tSize = useTranslations("parcelSize");
  const client = useQueryClient();
  const initial = toDraft(current.parcels);
  const [draft, setDraft] = useState<Draft>(initial);
  const [errors, setErrors] = useState<Record<string, ErrorKey>>({});
  const [confirming, setConfirming] = useState(false);
  const keys = [ENABLED, ...ENTRIES.map((entry) => entry.key)];
  const changed = keys.filter((key) => draft[key] !== initial[key]);

  const mutation = useMutation({
    mutationFn: (body: Body) => unwrap(api.PUT("/api/v1/admin/settings/parcels", { body })),
    onSuccess: (saved) => {
      client.setQueryData(queryKey, saved);
      toast.success(t("saved", { version: saved.version }));
    },
  });

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const found = validate(draft);
    setErrors(found);
    if (Object.keys(found).length > 0) {
      toast.error(t("fixErrors"));
      return;
    }
    setConfirming(true);
  }

  function label(key: string): string {
    if (key === ENABLED) return tp("field.enabled");
    const entry = ENTRIES.find((e) => e.key === key);
    if (!entry) return key;
    const name = tp(`field.${entry.field.name}` as "field.enabled");
    return entry.size ? `${tSize(entry.size)} · ${name}` : name;
  }

  function show(key: string, value: string | undefined): string {
    if (key === ENABLED) return value === "true" ? t("on") : t("off");
    const entry = ENTRIES.find((e) => e.key === key);
    return entry ? `${value ?? ""} ${tp(`unit.${entry.field.kind}`)}` : (value ?? "");
  }

  function input(entry: Entry) {
    const error = errors[entry.key];
    return (
      <Field
        key={entry.key}
        label={`${tp(`field.${entry.field.name}` as "field.enabled")} (${tp(`unit.${entry.field.kind}`)})`}
        error={error ? t(`error.${error}`, { min: 0, max: entry.field.max }) : null}
      >
        {(props) => (
          <Input
            {...props}
            inputMode={entry.field.kind === "minutes" ? "numeric" : "decimal"}
            value={draft[entry.key] ?? ""}
            onChange={(event) => {
              setDraft({ ...draft, [entry.key]: event.target.value });
            }}
          />
        )}
      </Field>
    );
  }

  return (
    <>
      <form noValidate onSubmit={submit} className="flex flex-col gap-6" aria-label={tp("title")}>
        <Card>
          <CardHeader>
            <CardTitle>{tp("title")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-6">
            <label className="flex items-center gap-3 text-body-sm">
              <input
                type="checkbox"
                className="size-5"
                checked={draft[ENABLED] === "true"}
                onChange={(event) => {
                  setDraft({ ...draft, [ENABLED]: String(event.target.checked) });
                }}
              />
              <span className="flex flex-col">
                <span className="font-semibold">{tp("field.enabled")}</span>
                <span className="text-caption text-text-secondary">{tp("enabledHint")}</span>
              </span>
            </label>
            <div className="grid gap-4 sm:grid-cols-2">
              {ENTRIES.filter((entry) => !entry.size).map(input)}
            </div>
            {SIZES.map((size) => (
              <fieldset key={size} className="flex flex-col gap-3 rounded-card border border-border p-3">
                <legend className="px-1 text-body-sm font-semibold">{tp("sizePricing", { size: tSize(size) })}</legend>
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  {ENTRIES.filter((entry) => entry.size === size).map(input)}
                </div>
              </fieldset>
            ))}
          </CardContent>
        </Card>
        <div className="flex flex-wrap justify-end gap-2">
          <Button
            type="button"
            variant="ghost"
            disabled={changed.length === 0}
            onClick={() => {
              setDraft(initial);
              setErrors({});
            }}
          >
            {t("discard")}
          </Button>
          <Button type="submit" disabled={changed.length === 0 || mutation.isPending}>
            {tp("save")}
          </Button>
        </div>
      </form>
      <FormDialog
        title={tp("confirmTitle")}
        description={t("confirmBody", { count: changed.length })}
        confirmLabel={t("confirm")}
        wide
        pending={mutation.isPending}
        onSubmit={() => mutation.mutateAsync(fromDraft(draft))}
        open={confirming}
        onOpenChange={setConfirming}
      >
        <table className="w-full text-left text-body-sm">
          <caption className="sr-only">{t("changes")}</caption>
          <thead className="text-caption text-text-secondary">
            <tr>
              <th scope="col" className="py-2 pr-3">{t("setting")}</th>
              <th scope="col" className="py-2 pr-3">{t("before")}</th>
              <th scope="col" className="py-2">{t("after")}</th>
            </tr>
          </thead>
          <tbody>
            {changed.map((key) => (
              <tr key={key} className="border-t border-border">
                <th scope="row" className="py-2 pr-3 font-normal">
                  {label(key)}
                </th>
                <td className="py-2 pr-3 text-text-secondary line-through">{show(key, initial[key])}</td>
                <td className="py-2 font-semibold">{show(key, draft[key])}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </FormDialog>
    </>
  );
}
