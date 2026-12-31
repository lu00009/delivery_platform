"use client";

import { Field } from "@adamago/ui/components/field";
import { Textarea } from "@adamago/ui/components/textarea";
import { Select } from "@adamago/ui/components/select";
import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { FormDialog } from "@/components/form-dialog";
import { api } from "@/lib/api";
import { formatDateTime, formatDistance, formatSantim, parseEtb } from "@/lib/format";

type Order = Schemas["AdminOrderDetailOut"];
type RefundChoice = Schemas["RefundChoice"];
type SettlementChoice = Schemas["SettlementChoice"];

const REASON_MAX = 500;
const PAID_STATUSES = new Set<Schemas["PaymentStatus"]>(["succeeded", "partially_refunded", "refunded"]);

/** What the customer paid for the order and has not had back (an estimate: the server decides). */
function unrefundedSantim(order: Order): number {
  const paid = order.payment.attempts.some((attempt) => PAID_STATUSES.has(attempt.status));
  return paid ? Math.max(0, order.total_santim - order.payment.refunded_santim) : 0;
}
const RADII_M = [2_000, 5_000, 10_000, 20_000] as const;
const REFUND_CHOICES: RefundChoice[] = ["full", "partial", "none"];
const SETTLEMENT_CHOICES: SettlementChoice[] = ["retain_platform", "compensate_merchant"];

interface ActionProps {
  order: Order;
  pending: boolean;
  /** Runs the API call through the page's mutation (toast, refetch); rejects on failure. */
  run: (call: () => Promise<unknown>) => Promise<unknown>;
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
  const t = useTranslations("orderActions");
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

/** Where the money the customer keeps paid goes: needed when a paid order ends without a full refund. */
function SettlementFields({
  choice,
  onChoice,
  reason,
  onReason,
  errors,
}: {
  choice: SettlementChoice | "";
  onChoice: (value: SettlementChoice | "") => void;
  reason: string;
  onReason: (value: string) => void;
  errors: { choice: string | null; reason: string | null };
}) {
  const t = useTranslations("orderActions");
  return (
    <fieldset className="flex flex-col gap-3 rounded-card border border-border p-3">
      <legend className="px-1 text-body-sm font-medium">{t("settlement")}</legend>
      <p className="text-caption text-text-secondary">{t("settlementHint")}</p>
      <Field label={t("settlementChoice")} error={errors.choice}>
        {(props) => (
          <Select
            {...props}
            value={choice}
            onChange={(event) => {
              onChoice(event.target.value as SettlementChoice | "");
            }}
          >
            <option value="">{t("choose")}</option>
            {SETTLEMENT_CHOICES.map((value) => (
              <option key={value} value={value}>
                {t(`settlementOption.${value}`)}
              </option>
            ))}
          </Select>
        )}
      </Field>
      <ReasonField label={t("settlementReason")} value={reason} onChange={onReason} error={errors.reason} />
    </fieldset>
  );
}

function useSettlement() {
  const t = useTranslations("orderActions");
  const [choice, setChoice] = useState<SettlementChoice | "">("");
  const [reason, setReason] = useState("");
  const [errors, setErrors] = useState<{ choice: string | null; reason: string | null }>({ choice: null, reason: null });
  return {
    reset() {
      setChoice("");
      setReason("");
      setErrors({ choice: null, reason: null });
    },
    /** The body's `settlement` (undefined when not needed), or false when invalid. */
    validate(needed: boolean): Schemas["SettlementIn"] | undefined | false {
      if (!needed) return undefined;
      const next = {
        choice: choice ? null : t("settlementRequired"),
        reason: reason.trim() ? null : t("reasonRequired"),
      };
      setErrors(next);
      if (next.choice || next.reason || !choice) return false;
      return { choice, reason: reason.trim() };
    },
    fields: (
      <SettlementFields
        choice={choice}
        onChoice={setChoice}
        reason={reason}
        onReason={setReason}
        errors={errors}
      />
    ),
  };
}

export function CancelOrderDialog({ order, pending, run }: ActionProps) {
  const t = useTranslations("orderActions");
  const [reason, setReason] = useState("");
  const [refund, setRefund] = useState<RefundChoice>("full");
  const [amount, setAmount] = useState("");
  const [errors, setErrors] = useState<{ reason: string | null; amount: string | null }>({ reason: null, amount: null });
  const settlement = useSettlement();
  const held = unrefundedSantim(order);
  const needsSettlement = held > 0 && refund !== "full";

  return (
    <FormDialog
      title={t("cancelTitle", { code: order.short_code })}
      description={held > 0 ? t("cancelPaidBody", { amount: formatSantim(held) }) : t("cancelUnpaidBody")}
      confirmLabel={t("cancelConfirm")}
      destructive
      wide
      pending={pending}
      onOpen={() => {
        setReason("");
        setRefund(held > 0 ? "full" : "none");
        setAmount("");
        setErrors({ reason: null, amount: null });
        settlement.reset();
      }}
      onSubmit={() => {
        const santim = refund === "partial" ? parseEtb(amount) : null;
        const next = {
          reason: reason.trim() ? null : t("reasonRequired"),
          amount:
            refund !== "partial"
              ? null
              : santim === null || santim <= 0
                ? t("amountInvalid")
                : santim > held
                  ? t("amountTooHigh", { max: formatSantim(held) })
                  : null,
        };
        setErrors(next);
        const settled = settlement.validate(needsSettlement);
        if (next.reason || next.amount || settled === false) return false;
        return run(() =>
          unwrap(
            api.POST("/api/v1/admin/orders/{order_id}/cancel", {
              params: { path: { order_id: order.id } },
              body: {
                reason: reason.trim(),
                refund,
                amount_santim: refund === "partial" ? santim : null,
                settlement: settled ?? null,
              },
            }),
          ),
        );
      }}
      trigger={(open) => (
        <Button variant="destructive-outline" onClick={open}>
          {t("cancel")}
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
                name="refund"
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
      {refund === "partial" ? (
        <Field label={t("refundAmount")} hint={t("refundAmountHint", { max: formatSantim(held) })} error={errors.amount}>
          {(props) => (
            <Input
              {...props}
              inputMode="decimal"
              value={amount}
              onChange={(event) => {
                setAmount(event.target.value);
              }}
            />
          )}
        </Field>
      ) : null}
      {needsSettlement ? settlement.fields : null}
    </FormDialog>
  );
}

export function FailOrderDialog({ order, pending, run }: ActionProps) {
  const t = useTranslations("orderActions");
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const settlement = useSettlement();
  const held = unrefundedSantim(order);

  return (
    <FormDialog
      title={t("failTitle", { code: order.short_code })}
      description={t("failBody")}
      confirmLabel={t("failConfirm")}
      destructive
      wide={held > 0}
      pending={pending}
      onOpen={() => {
        setReason("");
        setError(null);
        settlement.reset();
      }}
      onSubmit={() => {
        const reasonError = reason.trim() ? null : t("reasonRequired");
        setError(reasonError);
        const settled = settlement.validate(held > 0);
        if (reasonError || settled === false) return false;
        return run(() =>
          unwrap(
            api.POST("/api/v1/admin/orders/{order_id}/fail", {
              params: { path: { order_id: order.id } },
              body: { reason: reason.trim(), settlement: settled ?? null },
            }),
          ),
        );
      }}
      trigger={(open) => (
        <Button variant="secondary" onClick={open}>
          {t("fail")}
        </Button>
      )}
    >
      <ReasonField value={reason} onChange={setReason} error={error} />
      {held > 0 ? settlement.fields : null}
    </FormDialog>
  );
}

export function UnlockOtpDialog({ order, pending, run }: ActionProps) {
  const t = useTranslations("orderActions");
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  return (
    <FormDialog
      title={t("unlockTitle", { code: order.short_code })}
      description={t("unlockBody")}
      confirmLabel={t("unlockConfirm")}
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
        return run(() =>
          unwrap(
            api.POST("/api/v1/admin/orders/{order_id}/unlock-otp", {
              params: { path: { order_id: order.id } },
              body: { reason: reason.trim() },
            }),
          ),
        );
      }}
      trigger={(open) => (
        <Button variant="secondary" onClick={open}>
          {t("unlock")}
        </Button>
      )}
    >
      <ReasonField value={reason} onChange={setReason} error={error} />
    </FormDialog>
  );
}

const AUTO = "auto";

/** Pick a nearby online courier by hand, or hand the order back to automatic dispatch. */
export function ReassignDialog({ order, pending, run }: ActionProps) {
  const t = useTranslations("orderActions");
  const tVehicle = useTranslations("vehicle");
  const [open, setOpen] = useState(false);
  const [radius, setRadius] = useState<number>(10_000);
  const [pick, setPick] = useState<string>(AUTO);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);

  const nearby = useQuery({
    queryKey: ["admin", "orders", "nearby", order.id, radius],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/admin/orders/{order_id}/couriers", {
          params: { path: { order_id: order.id }, query: { radius_m: radius } },
        }),
      ),
    enabled: open,
    refetchInterval: open ? 15_000 : false,
  });

  return (
    <FormDialog
      title={t("reassignTitle", { code: order.short_code })}
      description={t("reassignBody")}
      confirmLabel={t("reassignConfirm")}
      wide
      pending={pending}
      onOpen={() => {
        setOpen(true);
        setPick(AUTO);
        setReason("");
        setError(null);
      }}
      onSubmit={() => {
        if (!reason.trim()) {
          setError(t("reasonRequired"));
          return false;
        }
        return run(() =>
          unwrap(
            api.POST("/api/v1/admin/orders/{order_id}/reassign", {
              params: { path: { order_id: order.id } },
              body: { courier_id: pick === AUTO ? null : pick, reason: reason.trim() },
            }),
          ),
        );
      }}
      onClose={() => {
        setOpen(false);
      }}
      trigger={(openDialog) => <Button onClick={openDialog}>{t("reassign")}</Button>}
    >
      <Field label={t("radius")}>
        {(props) => (
          <Select
            {...props}
            value={radius}
            onChange={(event) => {
              setRadius(Number(event.target.value));
            }}
          >
            {RADII_M.map((value) => (
              <option key={value} value={value}>
                {formatDistance(value)}
              </option>
            ))}
          </Select>
        )}
      </Field>
      <fieldset className="flex max-h-80 flex-col gap-1 overflow-y-auto rounded-card border border-border p-2">
        <legend className="px-1 text-body-sm font-medium">{t("courierChoice")}</legend>
        <label className="flex items-start gap-2 rounded-input p-2 text-body-sm hover:bg-surface-2">
          <input
            type="radio"
            name="courier"
            checked={pick === AUTO}
            onChange={() => {
              setPick(AUTO);
            }}
          />
          <span className="flex flex-col">
            <span className="font-medium">{t("auto")}</span>
            <span className="text-caption text-text-secondary">{t("autoHint")}</span>
          </span>
        </label>
        {nearby.isPending ? <p className="p-2 text-body-sm text-text-secondary">{t("loadingCouriers")}</p> : null}
        {nearby.isError ? (
          <p role="alert" className="p-2 text-body-sm text-error">
            {t("couriersError")}{" "}
            <button type="button" className="font-medium text-action hover:underline" onClick={() => void nearby.refetch()}>
              {t("retry")}
            </button>
          </p>
        ) : null}
        {nearby.isSuccess && nearby.data.length === 0 ? (
          <p className="p-2 text-body-sm text-text-secondary">{t("noCouriers")}</p>
        ) : null}
        {nearby.data?.map((courier) => (
          <label
            key={courier.id}
            className="flex items-start gap-2 rounded-input p-2 text-body-sm hover:bg-surface-2 has-[:disabled]:opacity-50"
          >
            <input
              type="radio"
              name="courier"
              disabled={!courier.assignable}
              checked={pick === courier.id}
              onChange={() => {
                setPick(courier.id);
              }}
            />
            <span className="flex flex-col">
              <span className="font-medium">
                {courier.full_name} · {formatDistance(courier.distance_m)}
              </span>
              <span className="text-caption text-text-secondary">
                {tVehicle(courier.vehicle_type)}
                {courier.rating_avg === null ? "" : ` · ★ ${courier.rating_avg.toFixed(1)}`}
                {courier.phone ? ` · ${courier.phone}` : ""}
                {" · "}
                {courier.location_fresh
                  ? t("seenAt", { time: formatDateTime(courier.last_location_at) })
                  : t("stale", { time: formatDateTime(courier.last_location_at) })}
              </span>
              {courier.id === order.courier_id ? (
                <span className="text-caption">{t("currentCourier")}</span>
              ) : courier.active_order_id ? (
                <span className="text-caption">{t("busy")}</span>
              ) : null}
            </span>
          </label>
        ))}
      </fieldset>
      <ReasonField value={reason} onChange={setReason} error={error} />
    </FormDialog>
  );
}
