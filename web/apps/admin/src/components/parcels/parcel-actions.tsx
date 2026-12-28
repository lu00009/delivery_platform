"use client";

import { Field } from "@adamago/ui/components/field";
import { Textarea } from "@adamago/ui/components/textarea";
import { Select } from "@adamago/ui/components/select";
import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { useTranslations } from "next-intl";
import { type ReactNode, useState } from "react";

import { EntityPicker } from "@/components/entity-picker";
import { FormDialog } from "@/components/form-dialog";
import { api } from "@/lib/api";
import { formatSantim, parseEtb } from "@/lib/format";
import { courierName, searchCouriers } from "@/lib/pickers";

type Parcel = Schemas["AdminParcelDetailOut"];
type RefundChoice = Schemas["RefundChoice"];
type SettlementChoice = Schemas["ParcelSettlementChoice"];

const REASON_MAX = 500;
const REFUND_CHOICES: RefundChoice[] = ["full", "partial", "none"];

export interface ParcelActionProps {
  parcel: Parcel;
  pending: boolean;
  /** Runs the API call through the page's mutation (toast, refetch); rejects on failure. */
  run: (call: () => Promise<Parcel>) => Promise<unknown>;
}

function ReasonField({
  value,
  onChange,
  error,
  label,
}: {
  value: string;
  onChange: (value: string) => void;
  error: string | null;
  label?: string;
}) {
  const t = useTranslations("parcelActions");
  return (
    <Field label={label ?? t("reason")} hint={t("reasonHint")} error={error}>
      {(props) => (
        <Textarea
          {...props}
          rows={3}
          maxLength={REASON_MAX}
          value={value}
          onChange={(event) => {
            onChange(event.target.value);
          }}
        />
      )}
    </Field>
  );
}

/** An amount in ETB, checked against `max` santim; null error when valid. */
function amountError(t: ReturnType<typeof useTranslations<"parcelActions">>, santim: number | null, max: number) {
  if (santim === null || santim <= 0) return t("amountInvalid");
  if (santim > max) return t("amountTooHigh", { max: formatSantim(max) });
  return null;
}

function AmountField({
  value,
  onChange,
  error,
  hint,
}: {
  value: string;
  onChange: (value: string) => void;
  error: string | null;
  hint: string;
}) {
  const t = useTranslations("parcelActions");
  return (
    <Field label={t("amount")} hint={hint} error={error}>
      {(props) => (
        <Input
          {...props}
          inputMode="decimal"
          value={value}
          onChange={(event) => {
            onChange(event.target.value);
          }}
        />
      )}
    </Field>
  );
}

/** A dialog asking only for a reason. */
function ReasonDialog({
  pending,
  run,
  title,
  description,
  confirmLabel,
  trigger,
  destructive,
  call,
}: Omit<ParcelActionProps, "parcel"> & {
  title: string;
  description: string;
  confirmLabel: string;
  trigger: (open: () => void) => ReactNode;
  destructive?: boolean;
  call: (reason: string) => Promise<Parcel>;
}) {
  const t = useTranslations("parcelActions");
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  return (
    <FormDialog
      title={title}
      description={description}
      confirmLabel={confirmLabel}
      destructive={destructive}
      pending={pending}
      onOpen={() => {
        setReason("");
        setError(null);
      }}
      onSubmit={() => {
        if (!reason.trim()) {
          setError(t("reasonRequired"));
          return false;
        }
        return run(() => call(reason.trim()));
      }}
      trigger={trigger}
    >
      <ReasonField value={reason} onChange={setReason} error={error} />
    </FormDialog>
  );
}

const path = (parcel: Parcel) => ({ path: { parcel_id: parcel.id } });

/** Send a carried parcel back to the sender with the same courier. */
export function ReturnParcelDialog(props: ParcelActionProps) {
  const t = useTranslations("parcelActions");
  const { parcel } = props;
  return (
    <ReasonDialog
      {...props}
      title={t("returnTitle", { code: parcel.short_code })}
      description={t("returnBody")}
      confirmLabel={t("returnConfirm")}
      trigger={(open) => (
        <Button variant="secondary" onClick={open}>
          {t("return")}
        </Button>
      )}
      call={(reason) =>
        unwrap(api.POST("/api/v1/admin/parcels/{parcel_id}/return", { params: path(parcel), body: { reason } }))
      }
    />
  );
}

/** Reset the wrong-code count of a locked pickup or delivery code. */
export function UnlockCodeDialog(props: ParcelActionProps) {
  const t = useTranslations("parcelActions");
  const { parcel } = props;
  return (
    <ReasonDialog
      {...props}
      title={t("unlockTitle", { code: parcel.short_code })}
      description={t("unlockBody")}
      confirmLabel={t("unlockConfirm")}
      trigger={(open) => (
        <Button variant="secondary" onClick={open}>
          {t("unlock")}
        </Button>
      )}
      call={(reason) =>
        unwrap(api.POST("/api/v1/admin/parcels/{parcel_id}/unlock-otp", { params: path(parcel), body: { reason } }))
      }
    />
  );
}

/** Clear the attention flag once it has been looked at. */
export function ResolveParcelDialog(props: ParcelActionProps) {
  const t = useTranslations("parcelActions");
  const { parcel } = props;
  return (
    <ReasonDialog
      {...props}
      title={t("resolveTitle", { code: parcel.short_code })}
      description={t("resolveBody")}
      confirmLabel={t("resolveConfirm")}
      trigger={(open) => (
        <Button variant="secondary" onClick={open}>
          {t("resolve")}
        </Button>
      )}
      call={(reason) =>
        unwrap(api.POST("/api/v1/admin/parcels/{parcel_id}/resolve", { params: path(parcel), body: { reason } }))
      }
    />
  );
}

/** Before pickup: give the parcel to a chosen courier, or search again automatically. */
export function ReassignParcelDialog({ parcel, pending, run }: ParcelActionProps) {
  const t = useTranslations("parcelActions");
  const [auto, setAuto] = useState(true);
  const [courierId, setCourierId] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [errors, setErrors] = useState<{ courier: string | null; reason: string | null }>({
    courier: null,
    reason: null,
  });

  return (
    <FormDialog
      title={t("reassignTitle", { code: parcel.short_code })}
      description={t("reassignBody")}
      confirmLabel={t("reassignConfirm")}
      wide
      pending={pending}
      onOpen={() => {
        setAuto(true);
        setCourierId(null);
        setReason("");
        setErrors({ courier: null, reason: null });
      }}
      onSubmit={() => {
        const next = {
          courier: !auto && courierId === null ? t("courierRequired") : null,
          reason: reason.trim() ? null : t("reasonRequired"),
        };
        setErrors(next);
        if (next.courier || next.reason) return false;
        return run(() =>
          unwrap(
            api.POST("/api/v1/admin/parcels/{parcel_id}/reassign", {
              params: path(parcel),
              body: { courier_id: auto ? null : courierId, reason: reason.trim() },
            }),
          ),
        );
      }}
      trigger={(open) => <Button onClick={open}>{t("reassign")}</Button>}
    >
      <fieldset className="flex flex-col gap-2">
        <legend className="text-body-sm font-medium">{t("courierChoice")}</legend>
        <label className="flex items-start gap-2 text-body-sm">
          <input
            type="radio"
            name="parcel-courier"
            checked={auto}
            onChange={() => {
              setAuto(true);
            }}
          />
          <span className="flex flex-col">
            <span className="font-medium">{t("auto")}</span>
            <span className="text-caption text-text-secondary">{t("autoHint")}</span>
          </span>
        </label>
        <label className="flex items-start gap-2 text-body-sm">
          <input
            type="radio"
            name="parcel-courier"
            checked={!auto}
            onChange={() => {
              setAuto(false);
            }}
          />
          <span className="flex flex-col">
            <span className="font-medium">{t("pick")}</span>
            <span className="text-caption text-text-secondary">{t("pickHint")}</span>
          </span>
        </label>
      </fieldset>
      {auto ? null : (
        <div className="flex flex-col gap-1">
          <EntityPicker
            label={t("courier")}
            value={courierId}
            onChange={(option) => {
              setCourierId(option?.id ?? null);
            }}
            kind="courier"
            search={searchCouriers}
            resolve={courierName}
          />
          {errors.courier ? (
            <p role="alert" className="text-body-sm text-error">
              {errors.courier}
            </p>
          ) : null}
        </div>
      )}
      <ReasonField value={reason} onChange={setReason} error={errors.reason} />
    </FormDialog>
  );
}

/**
 * Fail the parcel with a refund choice. Without a full refund of a paid parcel,
 * the kept money needs a settlement: the platform keeps it, or the courier is
 * paid its earning out of it (only when the parcel has a courier).
 */
export function FailParcelDialog({ parcel, pending, run }: ParcelActionProps) {
  const t = useTranslations("parcelActions");
  const held = parcel.refundable_santim;
  const settlementChoices: SettlementChoice[] = parcel.courier_id
    ? ["retain_platform", "compensate_courier"]
    : ["retain_platform"];
  const [reason, setReason] = useState("");
  const [refund, setRefund] = useState<RefundChoice>("full");
  const [amount, setAmount] = useState("");
  const [choice, setChoice] = useState<SettlementChoice | "">("");
  const [settlementReason, setSettlementReason] = useState("");
  const [errors, setErrors] = useState<Record<"reason" | "amount" | "choice" | "settlementReason", string | null>>({
    reason: null,
    amount: null,
    choice: null,
    settlementReason: null,
  });
  const needsSettlement = held > 0 && refund !== "full";

  return (
    <FormDialog
      title={t("failTitle", { code: parcel.short_code })}
      description={held > 0 ? t("failPaidBody", { amount: formatSantim(held) }) : t("failUnpaidBody")}
      confirmLabel={t("failConfirm")}
      destructive
      wide
      pending={pending}
      onOpen={() => {
        setReason("");
        setRefund("full");
        setAmount("");
        setChoice("");
        setSettlementReason("");
        setErrors({ reason: null, amount: null, choice: null, settlementReason: null });
      }}
      onSubmit={() => {
        const santim = refund === "partial" ? parseEtb(amount) : null;
        const next = {
          reason: reason.trim() ? null : t("reasonRequired"),
          amount: refund === "partial" ? amountError(t, santim, held) : null,
          choice: needsSettlement && !choice ? t("settlementRequired") : null,
          settlementReason: needsSettlement && !settlementReason.trim() ? t("reasonRequired") : null,
        };
        setErrors(next);
        if (Object.values(next).some(Boolean)) return false;
        return run(() =>
          unwrap(
            api.POST("/api/v1/admin/parcels/{parcel_id}/fail", {
              params: path(parcel),
              body: {
                reason: reason.trim(),
                refund: held > 0 ? refund : "full",
                amount_santim: refund === "partial" ? santim : null,
                settlement:
                  needsSettlement && choice ? { choice, reason: settlementReason.trim() } : null,
              },
            }),
          ),
        );
      }}
      trigger={(open) => (
        <Button variant="destructive-outline" onClick={open}>
          {t("fail")}
        </Button>
      )}
    >
      <ReasonField value={reason} onChange={setReason} error={errors.reason} />
      {held > 0 ? (
        <fieldset className="flex flex-col gap-2">
          <legend className="text-body-sm font-medium">{t("refund")}</legend>
          {REFUND_CHOICES.map((value) => (
            <label key={value} className="flex items-center gap-2 text-body-sm">
              <input
                type="radio"
                name="parcel-refund"
                value={value}
                checked={refund === value}
                onChange={() => {
                  setRefund(value);
                }}
              />
              {t(`refundOption.${value}`, { amount: formatSantim(held) })}
            </label>
          ))}
        </fieldset>
      ) : null}
      {refund === "partial" && held > 0 ? (
        <AmountField
          value={amount}
          onChange={setAmount}
          error={errors.amount}
          hint={t("amountHint", { max: formatSantim(held) })}
        />
      ) : null}
      {needsSettlement ? (
        <fieldset className="flex flex-col gap-3 rounded-card border border-border p-3">
          <legend className="px-1 text-body-sm font-medium">{t("settlement")}</legend>
          <p className="text-caption text-text-secondary">
            {t("settlementHint", { earning: formatSantim(parcel.courier_earning_santim) })}
          </p>
          <Field label={t("settlementChoice")} error={errors.choice}>
            {(props) => (
              <Select
                {...props}
                value={choice}
                onChange={(event) => {
                  setChoice(event.target.value as SettlementChoice | "");
                }}
              >
                <option value="">{t("choose")}</option>
                {settlementChoices.map((value) => (
                  <option key={value} value={value}>
                    {t(`settlementOption.${value}`)}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <ReasonField
            label={t("settlementReason")}
            value={settlementReason}
            onChange={setSettlementReason}
            error={errors.settlementReason}
          />
        </fieldset>
      ) : null}
    </FormDialog>
  );
}

/** A goodwill refund, in any status: the platform pays it, the courier keeps its earning. */
export function RefundParcelDialog({ parcel, pending, run }: ParcelActionProps) {
  const t = useTranslations("parcelActions");
  const max = parcel.refundable_santim;
  const [everything, setEverything] = useState(true);
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");
  const [key, setKey] = useState("");
  const [errors, setErrors] = useState<{ amount: string | null; reason: string | null }>({
    amount: null,
    reason: null,
  });

  return (
    <FormDialog
      title={t("refundTitle", { code: parcel.short_code })}
      description={t("refundBody", { amount: formatSantim(max) })}
      confirmLabel={t("refundConfirm")}
      pending={pending}
      onOpen={() => {
        setEverything(true);
        setAmount("");
        setReason("");
        setErrors({ amount: null, reason: null });
        // One key per dialog: a retry after a network error cannot refund twice.
        setKey(crypto.randomUUID());
      }}
      onSubmit={() => {
        const santim = everything ? null : parseEtb(amount);
        const next = {
          amount: everything ? null : amountError(t, santim, max),
          reason: reason.trim() ? null : t("reasonRequired"),
        };
        setErrors(next);
        if (next.amount || next.reason) return false;
        return run(() =>
          unwrap(
            api.POST("/api/v1/admin/parcels/{parcel_id}/refund", {
              params: { ...path(parcel), header: { "Idempotency-Key": key } },
              body: { amount_santim: santim, reason: reason.trim() },
            }),
          ),
        );
      }}
      trigger={(open) => (
        <Button variant="secondary" onClick={open}>
          {t("refundAction")}
        </Button>
      )}
    >
      <fieldset className="flex flex-col gap-2">
        <legend className="text-body-sm font-medium">{t("refundHow")}</legend>
        <label className="flex items-center gap-2 text-body-sm">
          <input
            type="radio"
            name="parcel-goodwill"
            checked={everything}
            onChange={() => {
              setEverything(true);
            }}
          />
          {t("refundEverything", { amount: formatSantim(max) })}
        </label>
        <label className="flex items-center gap-2 text-body-sm">
          <input
            type="radio"
            name="parcel-goodwill"
            checked={!everything}
            onChange={() => {
              setEverything(false);
            }}
          />
          {t("refundPart")}
        </label>
      </fieldset>
      {everything ? null : (
        <AmountField
          value={amount}
          onChange={setAmount}
          error={errors.amount}
          hint={t("amountHint", { max: formatSantim(max) })}
        />
      )}
      <ReasonField value={reason} onChange={setReason} error={errors.reason} />
    </FormDialog>
  );
}
