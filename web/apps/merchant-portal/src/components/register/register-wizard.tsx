"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { cn } from "@adamago/ui/lib/cn";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Check } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { type SubmitEvent, useId, useState } from "react";

import { Field, textareaClass } from "@/components/field";
import { type DayHours, HoursEditor, toDayHours, toHoursIn } from "@/components/hours-editor";
import { type LatLng, LocationPicker } from "@/components/location-picker";
import { PayoutAccountForm } from "@/components/payout-account-form";
import { usePortalConfig } from "@/components/portal-shell";
import { api } from "@/lib/api";
import { useErrorToast } from "@/lib/errors";
import { type OwnerMerchant, useMerchantState } from "@/lib/merchant";

import { DocumentsStep } from "./documents-step";
import { ReviewStep } from "./review-step";

export const STEPS = ["business", "category", "location", "hours", "payout", "documents", "review"] as const;
export type Step = (typeof STEPS)[number];
export type MerchantCategory = Schemas["MerchantCategory"];
export const CATEGORIES: MerchantCategory[] = ["food", "grocery_shop", "pharmacy"];

interface Business {
  name: string;
  description: string;
  phone: string;
}

/**
 * The registration, one step per page: business, category, location, hours,
 * payout account, documents, review and submit. The store is created as a draft when the
 * category is chosen and every later step saves at once, so the owner can stop
 * and carry on later, on the web or after a rejection.
 */
export function RegisterWizard() {
  const t = useTranslations("register");
  const { state, refresh } = useMerchantState();
  const merchant = state.kind === "ready" && state.merchant.view === "owner" ? state.merchant : null;
  const router = useRouter();
  const params = useSearchParams();
  const requested = STEPS.find((s) => s === params.get("step"));
  // Without a store only the first two steps make sense.
  const step: Step = !merchant && requested !== "category" ? "business" : (requested ?? "business");
  const index = STEPS.indexOf(step);

  const [business, setBusiness] = useState<Business>({
    name: merchant?.name ?? "",
    description: merchant?.description ?? "",
    phone: merchant?.phone ? `0${merchant.phone.slice(4)}` : "",
  });

  const go = (next: Step) => {
    router.push(`/register?step=${next}`);
  };
  const next = () => {
    const following = STEPS[index + 1];
    if (following) go(following);
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-1">
        <h1 className="font-display text-h1">{merchant?.status === "rejected" ? t("titleResubmit") : t("title")}</h1>
        <p className="text-body text-text-secondary">{t("subtitle")}</p>
      </div>
      <ol className="flex flex-wrap gap-2" aria-label={t("progress")}>
        {STEPS.map((s, i) => {
          const reachable = merchant !== null || i <= 1;
          return (
            <li key={s}>
              <button
                type="button"
                disabled={!reachable}
                aria-current={s === step ? "step" : undefined}
                onClick={() => {
                  go(s);
                }}
                className={cn(
                  "flex items-center gap-2 rounded-full border px-3 py-1 text-caption disabled:opacity-40",
                  s === step ? "border-action bg-primary-soft text-on-primary-soft font-semibold" : "border-border",
                )}
              >
                {i < index ? <Check aria-hidden className="size-3" /> : <span aria-hidden>{i + 1}</span>}
                {t(`steps.${s}`)}
              </button>
            </li>
          );
        })}
      </ol>
      <section className="rounded-card border border-border bg-surface shadow-card p-6">
        {step === "business" ? (
          <BusinessStep value={business} merchant={merchant} onChange={setBusiness} onDone={next} />
        ) : null}
        {step === "category" ? (
          <CategoryStep
            business={business}
            merchant={merchant}
            refresh={refresh}
            onDone={next}
            onBack={() => {
              go("business");
            }}
          />
        ) : null}
        {merchant && step === "location" ? <LocationStep merchant={merchant} refresh={refresh} onDone={next} /> : null}
        {merchant && step === "hours" ? <HoursStep merchant={merchant} refresh={refresh} onDone={next} /> : null}
        {merchant && step === "payout" ? (
          <div className="flex flex-col gap-4">
            <h2 className="font-display text-h2">{t("steps.payout")}</h2>
            <PayoutAccountForm
              merchantId={merchant.id}
              defaultHolder={merchant.name}
              onSaved={next}
              actions={(pending) => (
                <StepActions
                  pending={pending}
                  onBack={() => {
                    go("hours");
                  }}
                />
              )}
            />
          </div>
        ) : null}
        {merchant && step === "documents" ? <DocumentsStep merchant={merchant} refresh={refresh} onDone={next} /> : null}
        {merchant && step === "review" ? <ReviewStep merchant={merchant} refresh={refresh} onEdit={go} /> : null}
      </section>
    </div>
  );
}

type UpdateBody = Schemas["MerchantUpdateIn"];

/** PATCH the store, then reload it; failures toast. */
export function useUpdateMerchant(merchant: OwnerMerchant | null, refresh: () => Promise<void>) {
  const showError = useErrorToast();
  return useMutation({
    mutationFn: (body: UpdateBody) => {
      if (!merchant) throw new Error("no merchant to update");
      return unwrap(
        api.PATCH("/api/v1/merchants/{merchant_id}", { params: { path: { merchant_id: merchant.id } }, body }),
      );
    },
    meta: { silent: true },
    onError: showError,
    onSuccess: refresh,
  });
}

function StepActions({ pending, label, onBack }: { pending: boolean; label?: string; onBack?: () => void }) {
  const t = useTranslations("register");
  return (
    <div className="flex justify-between gap-2">
      {onBack ? (
        <Button type="button" variant="ghost" onClick={onBack}>
          {t("back")}
        </Button>
      ) : (
        <span />
      )}
      <Button type="submit" disabled={pending}>
        {label ?? t("saveContinue")}
      </Button>
    </div>
  );
}

function BusinessStep({
  value,
  merchant,
  onChange,
  onDone,
}: {
  value: Business;
  merchant: OwnerMerchant | null;
  onChange: (value: Business) => void;
  onDone: () => void;
}) {
  const t = useTranslations("register");
  const id = useId();
  const [errors, setErrors] = useState<{ name?: string; phone?: string }>({});
  const { refresh } = useMerchantState();
  const update = useUpdateMerchant(merchant, refresh);

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const found: typeof errors = {};
    if (!value.name.trim()) found.name = t("nameRequired");
    if (value.phone.trim() && !/^(\+?251|0)[79]\d{8}$/.test(value.phone.trim().replace(/\s/g, ""))) {
      found.phone = t("phoneInvalid");
    }
    if (!value.phone.trim()) found.phone = t("phoneRequired");
    setErrors(found);
    if (Object.keys(found).length > 0) return;
    if (!merchant) {
      onDone();
      return;
    }
    update.mutate(
      {
        name: value.name.trim(),
        description: value.description.trim() || null,
        phone: value.phone.trim().replace(/\s/g, ""),
      },
      { onSuccess: onDone },
    );
  }

  return (
    <form noValidate onSubmit={submit} className="flex flex-col gap-4">
      <h2 className="font-display text-h2">{t("steps.business")}</h2>
      <Field id={`${id}-name`} label={t("name")} error={errors.name}>
        <Input
          id={`${id}-name`}
          maxLength={120}
          autoComplete="organization"
          value={value.name}
          aria-invalid={errors.name ? true : undefined}
          onChange={(event) => {
            onChange({ ...value, name: event.target.value });
          }}
        />
      </Field>
      <Field id={`${id}-description`} label={t("description")} hint={t("descriptionHint")}>
        <textarea
          id={`${id}-description`}
          maxLength={1000}
          className={textareaClass}
          value={value.description}
          onChange={(event) => {
            onChange({ ...value, description: event.target.value });
          }}
        />
      </Field>
      <Field id={`${id}-phone`} label={t("phone")} hint={t("phoneHint")} error={errors.phone}>
        <Input
          id={`${id}-phone`}
          type="tel"
          inputMode="tel"
          autoComplete="tel"
          placeholder="0911223344"
          value={value.phone}
          aria-invalid={errors.phone ? true : undefined}
          onChange={(event) => {
            onChange({ ...value, phone: event.target.value });
          }}
        />
      </Field>
      <StepActions pending={update.isPending} />
    </form>
  );
}

function CategoryStep({
  business,
  merchant,
  refresh,
  onDone,
  onBack,
}: {
  business: Business;
  merchant: OwnerMerchant | null;
  refresh: () => Promise<void>;
  onDone: () => void;
  onBack: () => void;
}) {
  const t = useTranslations("register");
  const tc = useTranslations("categories");
  const [category, setCategory] = useState<MerchantCategory | null>(merchant?.category ?? null);
  const [error, setError] = useState(false);
  const showError = useErrorToast();
  // Types an admin switched off are left out; until the list loads (or if it fails), all are shown
  // and the API refuses a switched-off one. The merchant's own type always stays visible.
  const active = useQuery({
    queryKey: ["merchant-categories"],
    queryFn: () => unwrap(api.GET("/api/v1/merchant-categories")),
  });
  const choices = CATEGORIES.filter(
    (value) => !active.data || active.data.categories.includes(value) || value === merchant?.category,
  );
  const create = useMutation({
    mutationFn: (body: Schemas["MerchantCreateIn"]) => unwrap(api.POST("/api/v1/merchants", { body })),
    meta: { silent: true },
    onError: showError,
    onSuccess: refresh,
  });
  const update = useUpdateMerchant(merchant, refresh);
  const pending = create.isPending || update.isPending;

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!category) {
      setError(true);
      return;
    }
    if (merchant) {
      if (category === merchant.category) onDone();
      else update.mutate({ category }, { onSuccess: onDone });
      return;
    }
    if (!business.name.trim()) {
      onBack();
      return;
    }
    create.mutate(
      {
        name: business.name.trim(),
        category,
        description: business.description.trim() || null,
        phone: business.phone.trim().replace(/\s/g, "") || null,
      },
      { onSuccess: onDone },
    );
  }

  return (
    <form noValidate onSubmit={submit} className="flex flex-col gap-4">
      <fieldset className="flex flex-col gap-3">
        <legend className="mb-2 font-display text-h2">{t("steps.category")}</legend>
        {choices.map((value) => (
          <label
            key={value}
            className={cn(
              "flex cursor-pointer items-start gap-3 rounded-card border p-4",
              category === value ? "border-action bg-primary-soft text-on-primary-soft" : "border-border",
            )}
          >
            <input
              type="radio"
              name="category"
              value={value}
              checked={category === value}
              className="mt-1"
              onChange={() => {
                setCategory(value);
                setError(false);
              }}
            />
            <span className="flex flex-col">
              <span className="text-title">{tc(value)}</span>
              <span className="text-body-sm text-text-secondary">{tc(`${value}Hint`)}</span>
            </span>
          </label>
        ))}
      </fieldset>
      {error ? (
        <p role="alert" className="text-body-sm text-error">
          {t("categoryRequired")}
        </p>
      ) : null}
      <StepActions pending={pending} onBack={onBack} />
    </form>
  );
}

function LocationStep({
  merchant,
  refresh,
  onDone,
}: {
  merchant: OwnerMerchant;
  refresh: () => Promise<void>;
  onDone: () => void;
}) {
  const t = useTranslations("register");
  const id = useId();
  const { tileHost } = usePortalConfig();
  const [point, setPoint] = useState<LatLng | null>(
    merchant.latitude !== null && merchant.longitude !== null
      ? { latitude: merchant.latitude, longitude: merchant.longitude }
      : null,
  );
  const [address, setAddress] = useState(merchant.address_text ?? "");
  const [errors, setErrors] = useState<{ point?: string; address?: string }>({});
  const update = useUpdateMerchant(merchant, refresh);

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const found: typeof errors = {};
    if (!point) found.point = t("locationRequired");
    if (!address.trim()) found.address = t("addressRequired");
    setErrors(found);
    if (!point || Object.keys(found).length > 0) return;
    update.mutate(
      { latitude: point.latitude, longitude: point.longitude, address_text: address.trim() },
      { onSuccess: onDone },
    );
  }

  return (
    <form noValidate onSubmit={submit} className="flex flex-col gap-4">
      <h2 className="font-display text-h2">{t("steps.location")}</h2>
      <p className="text-body-sm text-text-secondary">{t("locationHint")}</p>
      <LocationPicker value={point} onChange={setPoint} tileHost={tileHost} />
      {errors.point ? (
        <p role="alert" className="text-body-sm text-error">
          {errors.point}
        </p>
      ) : null}
      <Field id={`${id}-address`} label={t("address")} hint={t("addressHint")} error={errors.address}>
        <Input
          id={`${id}-address`}
          maxLength={500}
          value={address}
          aria-invalid={errors.address ? true : undefined}
          onChange={(event) => {
            setAddress(event.target.value);
          }}
        />
      </Field>
      <StepActions pending={update.isPending} />
    </form>
  );
}

function HoursStep({
  merchant,
  refresh,
  onDone,
}: {
  merchant: OwnerMerchant;
  refresh: () => Promise<void>;
  onDone: () => void;
}) {
  const t = useTranslations("register");
  const [days, setDays] = useState<DayHours[]>(() => toDayHours(merchant.hours));
  const [invalidDay, setInvalidDay] = useState<number | null>(null);
  const update = useUpdateMerchant(merchant, refresh);

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const result = toHoursIn(days);
    if ("invalidDay" in result) {
      setInvalidDay(result.invalidDay);
      return;
    }
    setInvalidDay(null);
    update.mutate({ hours: result.hours }, { onSuccess: onDone });
  }

  return (
    <form noValidate onSubmit={submit} className="flex flex-col gap-4">
      <h2 className="font-display text-h2">{t("steps.hours")}</h2>
      <p className="text-body-sm text-text-secondary">{t("hoursHint")}</p>
      <HoursEditor value={days} onChange={setDays} invalidDay={invalidDay} />
      <StepActions pending={update.isPending} />
    </form>
  );
}
