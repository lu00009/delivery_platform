"use client";

import { Dialog } from "@adamago/ui/components/dialog";
import { Field } from "@adamago/ui/components/field";
import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { Skeleton } from "@adamago/ui/components/skeleton";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bike, Phone, Radio } from "lucide-react";
import dynamic from "next/dynamic";
import { useFormatter, useTranslations } from "next-intl";
import { useCallback, useEffect, useId, useRef, useState } from "react";

import { browserApi } from "@/lib/browser-api";
import { type RealtimeMessage, type SocketState, useRealtime } from "@/lib/realtime";

import { Price } from "./cards";
import type { MapMarker } from "./map-view";
import { StatusBadge, StatusTimeline, TERMINAL_STATUSES } from "./order-status";
import { LoadError } from "./states";

const MapView = dynamic(() => import("./map-view").then((m) => m.MapView), {
  ssr: false,
  loading: () => <Skeleton className="h-64 w-full rounded-card" />,
});

/** Polling: the fallback while the socket is down, and a slow safety net while it is up. */
const POLL_WITHOUT_SOCKET_MS = 5_000;
const POLL_WITH_SOCKET_MS = 30_000;

interface CourierPoint {
  lat: number;
  lng: number;
  at: string;
}

export function OrderTracking({ orderId, wsUrl }: { orderId: string; wsUrl: string }) {
  const t = useTranslations("orders");
  const format = useFormatter();
  const client = useQueryClient();
  const queryKey = ["order", orderId];
  const [live, setLive] = useState<CourierPoint | null>(null);
  // The poll interval reads the socket state at each tick, without re-creating the query.
  const socketState = useRef<SocketState>("connecting");

  const order = useQuery({
    queryKey,
    queryFn: () => unwrap(browserApi.GET("/api/v1/orders/{order_id}", { params: { path: { order_id: orderId } } })),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (status && TERMINAL_STATUSES.includes(status)) return false;
      return socketState.current === "open" ? POLL_WITH_SOCKET_MS : POLL_WITHOUT_SOCKET_MS;
    },
    staleTime: 0,
  });

  const terminal = order.data ? TERMINAL_STATUSES.includes(order.data.status) : false;
  const reload = useCallback(() => {
    void client.invalidateQueries({ queryKey: ["order", orderId] });
  }, [client, orderId]);

  const socket = useRealtime(wsUrl, {
    enabled: !terminal,
    onOpen: reload, // anything missed while disconnected
    onMessage: (message: RealtimeMessage) => {
      if (message.data.order_id !== orderId) return;
      if (message.type === "order.updated") reload();
      if (message.type === "courier.location") {
        const { lat, lng, recorded_at: at } = message.data;
        if (typeof lat === "number" && typeof lng === "number") setLive({ lat, lng, at: String(at) });
      }
    },
  });
  useEffect(() => {
    socketState.current = socket;
  }, [socket]);

  if (order.isPending) {
    return (
      <div className="flex flex-col gap-4" aria-busy="true">
        <Skeleton className="h-24 w-full rounded-card" />
        <Skeleton className="h-64 w-full rounded-card" />
      </div>
    );
  }
  if (order.isError) return <LoadError error={order.error} onRetry={() => void order.refetch()} />;

  const data = order.data;
  const courier = data.courier;
  const courierPoint =
    live ?? (courier?.latitude != null && courier.longitude != null ? { lat: courier.latitude, lng: courier.longitude, at: courier.location_at ?? "" } : null);
  const markers: MapMarker[] = [
    { id: "home", kind: "home", lat: data.delivery_address.latitude, lng: data.delivery_address.longitude, label: t("yourAddress") },
    ...(courierPoint && !terminal ? [{ id: "courier", kind: "courier" as const, lat: courierPoint.lat, lng: courierPoint.lng, label: t("courier") }] : []),
  ];

  return (
    <div className="grid gap-5 md:grid-cols-[1fr_20rem] lg:grid-cols-[1fr_22rem] lg:gap-8">
      <div className="flex flex-col gap-4">
        <section className="flex flex-col gap-3 rounded-card border border-border bg-surface p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-display text-title">{data.merchant_name}</h2>
            <span data-testid="order-status" data-status={data.status}>
              <StatusBadge status={data.status} />
            </span>
          </div>
          <p className="text-body-sm text-text-secondary">
            {data.short_code} · {format.dateTime(new Date(data.created_at), { dateStyle: "medium", timeStyle: "short" })}
          </p>
          {!terminal ? (
            <p className="flex items-center gap-2 text-caption text-text-secondary" role="status">
              <Radio className={`size-4 ${socket === "open" ? "text-success" : ""}`} aria-hidden />
              {socket === "open" ? t("live") : t("polling")}
            </p>
          ) : null}
          {data.cancel_reason ? <p className="text-body-sm text-error">{data.cancel_reason}</p> : null}
          {data.delivery_otp && !terminal ? (
            <p className="flex items-center justify-between gap-3 border-y border-border py-3 text-body-sm">
              {t("deliveryCode")} <strong className="font-display text-h2 tracking-widest tabular-nums">{data.delivery_otp}</strong>
            </p>
          ) : null}
          <StatusTimeline status={data.status} />
        </section>

        {!terminal || data.status === "delivered" ? (
          <MapView label={t("mapLabel")} center={courierPoint ?? { lat: markers[0]?.lat ?? 0, lng: markers[0]?.lng ?? 0 }} markers={markers} fit />
        ) : null}

        {courier ? (
          <section className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-border bg-surface p-4">
            <span className="flex items-center gap-3">
              <Bike className="size-5 text-text-secondary" aria-hidden />
              <span className="flex flex-col">
                <span className="text-label">{courier.full_name}</span>
                <span className="text-body-sm text-text-secondary">{t(`vehicle.${courier.vehicle_type}`)}</span>
              </span>
            </span>
            {courier.phone ? (
              <Button asChild variant="secondary" size="sm">
                <a href={`tel:${courier.phone}`}>
                  <Phone aria-hidden />
                  {t("callCourier")}
                </a>
              </Button>
            ) : null}
          </section>
        ) : data.dispatch_status === "searching" ? (
          <p className="text-body-sm text-text-secondary">{t("findingCourier")}</p>
        ) : null}
      </div>

      <aside className="flex flex-col gap-4 self-start">
        <section className="flex flex-col gap-2 rounded-card border border-border bg-surface p-4 text-body-sm">
          <h2 className="font-display text-title">{t("items", { count: data.items.reduce((n, i) => n + i.quantity, 0) })}</h2>
          <ul className="flex flex-col gap-1">
            {data.items.map((item) => (
              <li key={item.id} className="flex justify-between gap-2">
                <span>
                  {item.quantity} × {item.product_name}
                  {item.options.length ? <span className="text-text-secondary"> ({item.options.map((o) => o.name).join(", ")})</span> : null}
                </span>
                <Price santim={item.line_total_santim} />
              </li>
            ))}
          </ul>
          <dl className="mt-2 flex flex-col gap-1 border-t border-border pt-2">
            <Row label={t("subtotal")} santim={data.subtotal_santim} />
            <Row label={t("deliveryFee")} santim={data.delivery_fee_santim} />
            <Row label={t("serviceFee")} santim={data.service_fee_santim} />
            {data.discount_santim ? <Row label={t("discount")} santim={-data.discount_santim} /> : null}
            <Row label={t("total")} santim={data.total_santim} strong />
          </dl>
          <p className="mt-2 text-text-secondary">{data.delivery_address.address_text}</p>
        </section>
        {data.can_cancel ? <CancelOrder order={data} onCancelled={reload} /> : null}
      </aside>
    </div>
  );
}

function Row({ label, santim, strong = false }: { label: string; santim: number; strong?: boolean }) {
  return (
    <div className={`flex justify-between gap-2 ${strong ? "text-label" : ""}`}>
      <dt>{label}</dt>
      <dd>
        <Price santim={santim} />
      </dd>
    </div>
  );
}

function CancelOrder({ order, onCancelled }: { order: Schemas["OrderDetailOut"]; onCancelled: () => void }) {
  const t = useTranslations("orders");
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const reasonId = useId();
  const cancel = useMutation({
    mutationFn: () =>
      unwrap(
        browserApi.POST("/api/v1/orders/{order_id}/cancel", {
          params: { path: { order_id: order.id } },
          body: { reason: reason.trim() },
        }),
      ),
    onSuccess: () => {
      setOpen(false);
      onCancelled();
    },
  });
  return (
    <>
      <Button variant="destructive-outline" onClick={() => { setOpen(true); }}>
        {t("cancel")}
      </Button>
      <Dialog size="md" closeOnBackdrop open={open} onClose={() => { setOpen(false); }} title={t("cancelTitle")}>
        <form
          className="flex flex-col gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            if (reason.trim()) cancel.mutate();
          }}
        >
          <Field id={reasonId} label={t("cancelReason")}>
            <Input id={reasonId} required maxLength={500} value={reason} onChange={(event) => { setReason(event.target.value); }} />
          </Field>
          <Button type="submit" variant="destructive" disabled={!reason.trim() || cancel.isPending}>
            {t("confirmCancel")}
          </Button>
        </form>
      </Dialog>
    </>
  );
}
