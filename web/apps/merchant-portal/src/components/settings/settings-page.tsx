"use client";

import { Notice } from "@adamago/ui/components/notice";
import { Textarea } from "@adamago/ui/components/textarea";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { Thumb } from "@adamago/ui/components/thumb";
import { toast } from "@adamago/ui/components/toaster";
import { cn } from "@adamago/ui/lib/cn";
import { storeIconKeys } from "@adamago/ui/lib/store-icons";
import { useTranslations } from "next-intl";
import { type SubmitEvent, useId, useState } from "react";

import { Field } from "@adamago/ui/components/field";
import { type DayHours, HoursEditor, toDayHours, toHoursIn } from "@/components/hours-editor";
import { type LatLng, LocationPicker } from "@/components/location-picker";
import { PageHeader } from "@adamago/ui/components/page-header";
import { PayoutAccountForm } from "@/components/payout-account-form";
import { usePortalConfig } from "@/components/portal-shell";
import { useUpdateMerchant } from "@/components/register/register-wizard";
import { StoreSwitch } from "@/components/store-switch";
import { UploadButton } from "@/components/upload-button";
import { type OwnerMerchant, useMerchant } from "@/lib/merchant";
import { isLive } from "@/lib/nav";

import { Section } from "@/components/section";

import { StaffSection } from "./staff-section";

/** The owner's store settings. While the registration is under review nothing can change. */
export function SettingsPage() {
  const t = useTranslations("settings");
  const { owner, refresh } = useMerchant();
  if (!owner) return null;
  const locked = owner.status === "submitted";
  return (
    <div className="flex max-w-4xl flex-col gap-5">
      <PageHeader title={t("title")} description={t("subtitle")} />
      {locked ? (
        <Notice tone="warning" role="status">
          {t("lockedInReview")}
        </Notice>
      ) : null}
      <StoreSection merchant={owner} refresh={refresh} locked={locked} />
      <ProfileSection key={`profile-${owner.updated_at}`} merchant={owner} refresh={refresh} locked={locked} />
      <ImagesSection merchant={owner} refresh={refresh} locked={locked} />
      <HoursSection key={`hours-${owner.updated_at}`} merchant={owner} refresh={refresh} locked={locked} />
      <div id="payout-account" className="scroll-mt-20">
        <PayoutSection merchant={owner} />
      </div>
      <StaffSection merchantId={owner.id} />
    </div>
  );
}

/** Where payouts go. Changeable in any status, even during the review. */
function PayoutSection({ merchant }: { merchant: OwnerMerchant }) {
  const t = useTranslations("payoutAccount");
  return (
    <Section title={t("title")}>
      <PayoutAccountForm
        merchantId={merchant.id}
        defaultHolder={merchant.name}
        onSaved={() => {
          toast.success(t("saved"));
        }}
        actions={(pending) => (
          <div className="flex justify-end">
            <Button type="submit" disabled={pending}>
              {t("save")}
            </Button>
          </div>
        )}
      />
    </Section>
  );
}

interface SectionProps {
  merchant: OwnerMerchant;
  refresh: () => Promise<void>;
  locked: boolean;
}

function StoreSection({ merchant, refresh, locked }: SectionProps) {
  const t = useTranslations("settings");
  const id = useId();
  const [prep, setPrep] = useState(String(merchant.prep_time_default_min));
  const [error, setError] = useState<string | null>(null);
  const update = useUpdateMerchant(merchant, refresh);

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const minutes = Number.parseInt(prep, 10);
    if (!/^\d+$/.test(prep.trim()) || minutes < 1 || minutes > 240) {
      setError(t("prepInvalid"));
      return;
    }
    setError(null);
    update.mutate(
      { prep_time_default_min: minutes },
      {
        onSuccess: () => {
          toast.success(t("saved"));
        },
      },
    );
  }

  return (
    <Section title={t("store")} description={t("storeHint")}>
      {isLive(merchant) ? <StoreSwitch /> : <p className="text-body-sm text-text-secondary">{t("openAfterApproval")}</p>}
      <form noValidate onSubmit={submit} className="flex flex-wrap items-end gap-3">
        <div className="w-48">
          <Field id={`${id}-prep`} label={t("prepTime")} error={error}>
            <Input
              id={`${id}-prep`}
              inputMode="numeric"
              value={prep}
              disabled={locked}
              aria-invalid={error ? true : undefined}
              onChange={(event) => {
                setPrep(event.target.value);
              }}
            />
          </Field>
        </div>
        <Button type="submit" variant="secondary" disabled={locked || update.isPending}>
          {t("save")}
        </Button>
      </form>
      <p className="text-caption font-normal text-text-secondary">{t("prepHint")}</p>
    </Section>
  );
}

function ProfileSection({ merchant, refresh, locked }: SectionProps) {
  const t = useTranslations("settings");
  const tr = useTranslations("register");
  const tc = useTranslations("categories");
  const id = useId();
  const { tileHost } = usePortalConfig();
  const [form, setForm] = useState({
    name: merchant.name,
    description: merchant.description ?? "",
    phone: merchant.phone ? `0${merchant.phone.slice(4)}` : "",
    address: merchant.address_text ?? "",
  });
  const [point, setPoint] = useState<LatLng | null>(
    merchant.latitude !== null && merchant.longitude !== null
      ? { latitude: merchant.latitude, longitude: merchant.longitude }
      : null,
  );
  const [errors, setErrors] = useState<Record<string, string>>({});
  const update = useUpdateMerchant(merchant, refresh);

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const found: Record<string, string> = {};
    if (!form.name.trim()) found.name = tr("nameRequired");
    const phone = form.phone.trim().replace(/\s/g, "");
    if (!phone) found.phone = tr("phoneRequired");
    else if (!/^(\+?251|0)[79]\d{8}$/.test(phone)) found.phone = tr("phoneInvalid");
    if (!form.address.trim()) found.address = tr("addressRequired");
    setErrors(found);
    if (Object.keys(found).length > 0) return;
    update.mutate(
      {
        name: form.name.trim(),
        description: form.description.trim() || null,
        phone,
        address_text: form.address.trim(),
        ...(point ? { latitude: point.latitude, longitude: point.longitude } : {}),
      },
      {
        onSuccess: () => {
          toast.success(t("saved"));
        },
      },
    );
  }

  const set = (name: keyof typeof form) => (event: { target: { value: string } }) => {
    setForm({ ...form, [name]: event.target.value });
  };

  return (
    <Section title={t("profile")}>
      <form noValidate onSubmit={submit} className="flex flex-col gap-4">
        <fieldset disabled={locked} className="flex flex-col gap-4">
          <Field id={`${id}-name`} label={tr("name")} error={errors.name}>
            <Input id={`${id}-name`} maxLength={120} value={form.name} onChange={set("name")} aria-invalid={errors.name ? true : undefined} />
          </Field>
          <Field id={`${id}-category`} label={tr("steps.category")} hint={t("categoryFixed")}>
            <Input id={`${id}-category`} value={tc(merchant.category)} readOnly disabled />
          </Field>
          <Field id={`${id}-description`} label={tr("description")}>
            <Textarea id={`${id}-description`} maxLength={1000} value={form.description} onChange={set("description")} />
          </Field>
          <Field id={`${id}-phone`} label={tr("phone")} error={errors.phone}>
            <Input id={`${id}-phone`} type="tel" value={form.phone} onChange={set("phone")} aria-invalid={errors.phone ? true : undefined} />
          </Field>
          <LocationPicker value={point} onChange={setPoint} tileHost={tileHost} merchantId={merchant.id} />
          <Field id={`${id}-address`} label={tr("address")} error={errors.address}>
            <Input id={`${id}-address`} maxLength={500} value={form.address} onChange={set("address")} aria-invalid={errors.address ? true : undefined} />
          </Field>
        </fieldset>
        <div className="flex justify-end">
          <Button type="submit" disabled={locked || update.isPending}>
            {t("save")}
          </Button>
        </div>
      </form>
    </Section>
  );
}

function ImagesSection({ merchant, refresh, locked }: SectionProps) {
  const t = useTranslations("settings");
  const update = useUpdateMerchant(merchant, refresh);
  const images = [
    { field: "logo_key", label: t("logo"), url: merchant.logo_url, square: true },
    { field: "cover_key", label: t("cover"), url: merchant.cover_url, square: false },
  ] as const;
  return (
    <Section title={t("images")} description={t("imagesHint")}>
      <div className="grid gap-5 sm:grid-cols-2">
        {images.map(({ field, ...image }) => (
          <ImageField
            key={field}
            {...image}
            iconKey={storeIconKeys[merchant.category]}
            disabled={locked || update.isPending}
            onChange={(key) => update.mutateAsync({ [field]: key })}
          />
        ))}
      </div>
    </Section>
  );
}

/** The logo or the cover, in the shape customers see. Each is changed on its own. */
function ImageField({
  label,
  url,
  square,
  iconKey,
  disabled,
  onChange,
}: {
  label: string;
  url: string | null;
  square: boolean;
  iconKey: string;
  disabled: boolean;
  onChange: (key: string | null) => Promise<unknown>;
}) {
  const t = useTranslations("settings");
  const [preview, setPreview] = useState<string | null>(null);
  return (
    <div className="flex flex-col gap-3">
      <p className="text-label">{label}</p>
      <Thumb
        src={preview ?? url}
        alt={label}
        iconKey={iconKey}
        iconSize={square ? 80 : 128}
        className={cn(
          "rounded-card border border-border",
          square ? "aspect-square w-32" : "aspect-[16/9] w-full",
          preview && "opacity-60",
        )}
      />
      {url || preview ? null : <p className="text-caption text-text-secondary">{t("noImage")}</p>}
      <div className="flex flex-wrap items-start gap-2">
        <UploadButton
          purpose="merchant_logo"
          label={url ? t("replace") : t("upload")}
          disabled={disabled}
          onPreview={setPreview}
          onUploaded={(upload) => onChange(upload.objectKey)}
        />
        {url ? (
          <Button
            variant="ghost"
            size="sm"
            disabled={disabled}
            onClick={() => {
              // useUpdateMerchant shows the error.
              onChange(null).catch(() => undefined);
            }}
          >
            {t("remove")}
          </Button>
        ) : null}
      </div>
    </div>
  );
}

function HoursSection({ merchant, refresh, locked }: SectionProps) {
  const t = useTranslations("settings");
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
    update.mutate(
      { hours: result.hours },
      {
        onSuccess: () => {
          toast.success(t("saved"));
        },
      },
    );
  }
  return (
    <Section title={t("hours")}>
      <form noValidate onSubmit={submit} className="flex flex-col gap-4">
        <fieldset disabled={locked}>
          <HoursEditor value={days} onChange={setDays} invalidDay={invalidDay} />
        </fieldset>
        <div className="flex justify-end">
          <Button type="submit" disabled={locked || update.isPending}>
            {t("save")}
          </Button>
        </div>
      </form>
    </Section>
  );
}
