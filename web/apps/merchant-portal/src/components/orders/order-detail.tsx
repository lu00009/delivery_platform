"use client";

import { choiceVariants } from "@adamago/ui/components/choice";
import { IconButton } from "@adamago/ui/components/icon-button";
import { Badge } from "@adamago/ui/components/badge";
import { Textarea } from "@adamago/ui/components/textarea";
import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";
import { useTranslations } from "next-intl";
import { type SubmitEvent, useId, useState } from "react";

import { Dialog, DialogFooter } from "@adamago/ui/components/dialog";
import { Field, FieldError } from "@adamago/ui/components/field";
import { DetailSkeleton, QueryError } from "@/components/query-state";
import { api } from "@/lib/api";
import { useErrorToast } from "@/lib/errors";
import { useFormat } from "@/lib/format";
import { useMerchant } from "@/lib/merchant";

import { Countdown, orderKeys, orderTone } from "./shared";

type Order = Schemas["MerchantOrderDetailOut"];
type RejectCode = Schemas["RejectReasonCode"];
const PREP_CHOICES = [10, 15, 20, 30, 45, 60];
const REJECT_CODES: RejectCode[] = ["OUT_OF_STOCK", "CLOSING", "TOO_BUSY", "OTHER"];

/** One order: items, customer, money, history and the next action. */
export function OrderDetail({ orderId, onClose }: { orderId: string; onClose: () => void }) {
  const t = useTranslations("orders");
  const ts = useTranslations("orderStatus");
  const format = useFormat();
  const query = useQuery({
    queryKey: orderKeys.detail(orderId),
    queryFn: () =>
      unwrap(api.GET("/api/v1/merchant/orders/{order_id}", { params: { path: { order_id: orderId } } })),
  });
  if (query.isPending) return <DetailSkeleton />;
  if (query.isError) {
    return (
      <QueryError
        error={query.error}
        onRetry={() => {
          void query.refetch();
        }}
      />
    );
  }
  const order = query.data;

  return (
    <article className="flex flex-col gap-5 rounded-card border border-border bg-surface p-4 sm:p-5">
      <header className="flex items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <h2 className="font-display text-h2">#{order.short_code}</h2>
            <Badge tone={orderTone(order.status)}>{ts(order.status)}</Badge>
          </div>
          <p className="text-body-sm text-text-secondary">{t("placedAt", { time: format.dateTime(order.created_at) })}</p>
          {order.status === "payment_confirmed" && order.accept_deadline_at ? (
            <Countdown deadline={order.accept_deadline_at} />
          ) : null}
          {order.cancel_reason ? <p className="text-body-sm text-error">{t("reason", { reason: order.cancel_reason })}</p> : null}
        </div>
        <IconButton label={t("close")} onClick={onClose}>
          <X aria-hidden />
        </IconButton>
      </header>

      <Actions order={order} />

      <section className="flex flex-col gap-2">
        <h3 className="text-label">{t("itemsTitle")}</h3>
        <ul className="flex flex-col divide-y divide-border border-y border-border">
          {order.items.map((item) => (
            <li key={item.id} className="flex justify-between gap-3 py-2">
              <span className="flex flex-col">
                <span className="text-body-sm font-medium">
                  {item.quantity} × {item.product_name}
                </span>
                {item.options.map((option) => (
                  <span key={option.option_id} className="text-caption text-text-secondary">
                    {option.group_name}: {option.name}
                  </span>
                ))}
                {item.note ? <span className="text-caption italic">{t("note", { note: item.note })}</span> : null}
              </span>
              <span className="whitespace-nowrap text-body-sm tabular-nums">{format.money(item.line_total_santim)}</span>
            </li>
          ))}
        </ul>
        <dl className="grid grid-cols-2 gap-1 text-body-sm">
          <dt className="text-text-secondary">{t("subtotal")}</dt>
          <dd className="text-right tabular-nums">{format.money(order.subtotal_santim)}</dd>
          <dt className="text-text-secondary">{t("commission")}</dt>
          <dd className="text-right tabular-nums">−{format.money(order.commission_santim)}</dd>
          <dt className="font-medium">{t("youEarn")}</dt>
          <dd className="text-right font-medium tabular-nums">{format.money(order.subtotal_santim - order.commission_santim)}</dd>
        </dl>
      </section>

      <section className="flex flex-col gap-1 text-body-sm">
        <h3 className="text-label">{t("customer")}</h3>
        <p>{t("customerPhone", { phone: order.customer_phone_masked })}</p>
        {order.delivery_address ? (
          <>
            <p>{t("deliverTo", { address: order.delivery_address.address_text })}</p>
            {order.delivery_address.landmark ? <p>{t("landmark", { landmark: order.delivery_address.landmark })}</p> : null}
            <p className="text-text-secondary">{t("distance", { km: (order.distance_m / 1000).toFixed(1) })}</p>
          </>
        ) : (
          <p className="text-text-secondary">{t("addressAfterAccept")}</p>
        )}
      </section>

      <section className="flex flex-col gap-1">
        <h3 className="text-label">{t("history")}</h3>
        <ol className="flex flex-col gap-1 text-caption font-normal text-text-secondary">
          {order.history.map((change) => (
            <li key={`${change.to_status}-${change.created_at}`}>
              {format.dateTime(change.created_at)} · {ts(change.to_status)}
              {change.reason ? ` · ${change.reason}` : ""}
            </li>
          ))}
        </ol>
      </section>
    </article>
  );
}

function useOrderAction(order: Order) {
  const client = useQueryClient();
  const showError = useErrorToast();
  return useMutation({
    mutationFn: (action: () => Promise<Order>) => action(),
    meta: { silent: true },
    onError: async (error) => {
      showError(error);
      // INVALID_TRANSITION: someone (or the timeout) changed it first; show the latest.
      await client.invalidateQueries({ queryKey: ["orders"] });
    },
    onSuccess: async (updated) => {
      client.setQueryData(orderKeys.detail(order.id), updated);
      await client.invalidateQueries({ queryKey: ["orders"] });
    },
  });
}

function Actions({ order }: { order: Order }) {
  const t = useTranslations("orders");
  const mutation = useOrderAction(order);
  const [dialog, setDialog] = useState<"accept" | "reject" | null>(null);
  const path = { params: { path: { order_id: order.id } } };

  if (order.status === "payment_confirmed") {
    return (
      <div className="flex flex-wrap gap-2">
        <Button onClick={() => { setDialog("accept"); }}>{t("accept")}</Button>
        <Button variant="destructive-outline" onClick={() => { setDialog("reject"); }}>
          {t("reject")}
        </Button>
        <AcceptDialog
          open={dialog === "accept"}
          pending={mutation.isPending}
          onCancel={() => { setDialog(null); }}
          onAccept={(minutes) => {
            mutation.mutate(
              () => unwrap(api.POST("/api/v1/merchant/orders/{order_id}/accept", { ...path, body: { prep_minutes: minutes } })),
              {
                onSuccess: () => {
                  setDialog(null);
                  toast.success(t("accepted"));
                },
              },
            );
          }}
        />
        <RejectDialog
          open={dialog === "reject"}
          pending={mutation.isPending}
          onCancel={() => { setDialog(null); }}
          onReject={(body) => {
            mutation.mutate(() => unwrap(api.POST("/api/v1/merchant/orders/{order_id}/reject", { ...path, body })), {
              onSuccess: () => {
                setDialog(null);
                toast.success(t("rejected"));
              },
            });
          }}
        />
      </div>
    );
  }
  if (order.status === "accepted") {
    return (
      <Button
        className="self-start"
        disabled={mutation.isPending}
        onClick={() => {
          mutation.mutate(() => unwrap(api.POST("/api/v1/merchant/orders/{order_id}/preparing", path)));
        }}
      >
        {t("markPreparing")}
      </Button>
    );
  }
  if (order.status === "preparing") {
    return (
      <Button
        className="self-start"
        disabled={mutation.isPending}
        onClick={() => {
          mutation.mutate(() => unwrap(api.POST("/api/v1/merchant/orders/{order_id}/ready", path)));
        }}
      >
        {t("markReady")}
      </Button>
    );
  }
  if (order.status === "ready_for_pickup" || order.status === "courier_assigned") {
    return <p className="text-body-sm text-text-secondary">{t("waitingCourier")}</p>;
  }
  return null;
}

function AcceptDialog({
  open,
  pending,
  onCancel,
  onAccept,
}: {
  open: boolean;
  pending: boolean;
  onCancel: () => void;
  onAccept: (minutes: number) => void;
}) {
  const t = useTranslations("orders");
  const tc = useTranslations("common");
  const id = useId();
  const { merchant } = useMerchant();
  const [minutes, setMinutes] = useState(String(merchant.prep_time_default_min));
  const value = Number.parseInt(minutes, 10);
  const valid = /^\d+$/.test(minutes) && value >= 5 && value <= 120;
  return (
    <Dialog open={open} onClose={onCancel} title={t("prepTitle")}>
      <div className="flex flex-wrap gap-2">
        {PREP_CHOICES.map((choice) => (
          <button
            key={choice}
            type="button"
            aria-pressed={value === choice}
            onClick={() => { setMinutes(String(choice)); }}
            className={choiceVariants({ shape: "chip", selected: value === choice })}
          >
            {t("minutes", { minutes: choice })}
          </button>
        ))}
      </div>
      <Field id={`${id}-minutes`} label={t("prepCustom")} error={valid ? null : t("prepInvalid")}>
        <Input id={`${id}-minutes`} inputMode="numeric" className="w-32" value={minutes} onChange={(e) => { setMinutes(e.target.value); }} />
      </Field>
      <DialogFooter>
        <Button type="button" variant="secondary" onClick={onCancel}>
          {tc("cancel")}
        </Button>
        <Button disabled={!valid || pending} onClick={() => { onAccept(value); }}>
          {t("acceptWithTime", { minutes: valid ? value : "–" })}
        </Button>
      </DialogFooter>
    </Dialog>
  );
}

function RejectDialog({
  open,
  pending,
  onCancel,
  onReject,
}: {
  open: boolean;
  pending: boolean;
  onCancel: () => void;
  onReject: (body: Schemas["MerchantRejectIn"]) => void;
}) {
  const t = useTranslations("orders");
  const tc = useTranslations("common");
  const id = useId();
  const [code, setCode] = useState<RejectCode | null>(null);
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!code) {
      setError(t("rejectReasonRequired"));
      return;
    }
    if (code === "OTHER" && !note.trim()) {
      setError(t("rejectNoteRequired"));
      return;
    }
    onReject({ reason_code: code, note: note.trim() || null });
  }
  return (
    <Dialog open={open} onClose={onCancel} title={t("rejectTitle")} description={t("rejectBody")}>
      <form noValidate onSubmit={submit} className="flex flex-col gap-4">
        <fieldset className="flex flex-col gap-2">
          <legend className="sr-only">{t("rejectTitle")}</legend>
          {REJECT_CODES.map((value) => (
            <label key={value} className="flex min-h-control-sm cursor-pointer items-center gap-2 text-body-sm">
              <input type="radio" name="reason" checked={code === value} onChange={() => { setCode(value); setError(null); }} />
              {t(`rejectReasons.${value}`)}
            </label>
          ))}
        </fieldset>
        <Field id={`${id}-note`} label={t("rejectNote")}>
          <Textarea id={`${id}-note`} maxLength={500} value={note} onChange={(e) => { setNote(e.target.value); }} />
        </Field>
        {error ? <FieldError>{error}</FieldError> : null}
        <DialogFooter>
          <Button type="button" variant="secondary" onClick={onCancel}>
            {tc("cancel")}
          </Button>
          <Button type="submit" variant="destructive" disabled={pending}>
            {t("rejectConfirm")}
          </Button>
        </DialogFooter>
      </form>
    </Dialog>
  );
}
