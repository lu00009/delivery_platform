"use client";

import { Notice } from "@adamago/ui/components/notice";
import { type Schemas, unwrap } from "@adamago/api-client";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/card";
import { Skeleton } from "@adamago/ui/components/skeleton";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Activity, TriangleAlert } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useEffect, useRef } from "react";

import { useLeaflet, popupContent } from "@/components/map/use-leaflet";
import { PageHeader } from "@/components/page-header";
import { QueryError } from "@/components/query-state";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

type LiveMapData = Schemas["LiveMapOut"];

const REFRESH_MS = 10_000;

/** Marker colours: design tokens, so they follow the light/dark theme. */
const COLOURS = {
  idle: "--ag-color-success",
  busy: "--ag-color-info",
  stale: "--ag-color-text-secondary",
  dropoff: "--ag-color-warning",
  attention: "--ag-color-error",
  pickup: "--ag-color-text",
} as const;
type Colour = keyof typeof COLOURS;

/** The token's value now (SVG attributes, unlike CSS, cannot use var()). */
function tokenColours(): Record<Colour, string> {
  const style = getComputedStyle(document.documentElement);
  const entries = Object.entries(COLOURS).map(([name, token]) => [name, style.getPropertyValue(token).trim() || "#666"]);
  return Object.fromEntries(entries) as Record<Colour, string>;
}

/** Online couriers and active deliveries, refreshed every 10 seconds. */
export function LiveMap({ tileHost }: { tileHost: string | null }) {
  const t = useTranslations("liveMap");
  const query = useQuery({
    queryKey: ["admin", "live-map"],
    queryFn: () => unwrap(api.GET("/api/v1/admin/live-map")),
    refetchInterval: REFRESH_MS,
    refetchIntervalInBackground: false,
    placeholderData: keepPreviousData,
  });
  const data = query.data;
  const attention = data?.deliveries.filter((d) => d.needs_attention) ?? [];
  const idle = data?.couriers.filter((c) => c.active_order_id === null).length ?? 0;

  return (
    <>
      <PageHeader
        title={t("title")}
        description={data ? t("updatedAt", { time: formatDateTime(data.generated_at) }) : t("subtitle")}
      />
      {query.isError && !data ? <QueryError error={query.error} onRetry={() => void query.refetch()} /> : null}
      {query.isError && data ? (
        <p role="alert" className="text-body-sm text-error">
          {t("refreshFailed")}
        </p>
      ) : null}
      {data?.truncated ? (
        <Notice role="status" tone="warning">
          {t("truncated")}
        </Notice>
      ) : null}
      <div className="grid gap-5 lg:grid-cols-[1fr_18rem]">
        <div className="flex flex-col gap-2">
          {tileHost ? (
            <MapView tileHost={tileHost} data={data} />
          ) : (
            <p className="rounded-card border border-border bg-surface p-6 text-body-sm">{t("noTiles")}</p>
          )}
          <Legend />
        </div>
        <div className="flex flex-col gap-4">
          <Card>
            <CardHeader>
              <CardTitle icon={Activity} tone="primary">{t("summary")}</CardTitle>
            </CardHeader>
            <CardContent>
              {query.isPending ? (
                <Skeleton className="h-16" />
              ) : (
                <dl className="grid grid-cols-2 gap-3 text-body-sm">
                  <dt className="text-text-secondary">{t("couriersOnline")}</dt>
                  <dd className="text-right font-medium">{data?.couriers.length ?? 0}</dd>
                  <dt className="text-text-secondary">{t("couriersIdle")}</dt>
                  <dd className="text-right font-medium">{idle}</dd>
                  <dt className="text-text-secondary">{t("deliveries")}</dt>
                  <dd className="text-right font-medium">{data?.deliveries.length ?? 0}</dd>
                  <dt className="text-text-secondary">{t("needsAttention")}</dt>
                  <dd className="text-right font-medium">{attention.length}</dd>
                </dl>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle icon={TriangleAlert} tone="warning">{t("needsAttention")}</CardTitle>
            </CardHeader>
            <CardContent>
              {query.isPending ? (
                <Skeleton className="h-16" />
              ) : attention.length === 0 ? (
                <p className="text-body-sm text-text-secondary">{t("noAttention")}</p>
              ) : (
                <ul className="flex flex-col gap-2">
                  {attention.map((delivery) => (
                    <li key={delivery.order_id} className="text-body-sm">
                      <Link className="font-mono font-medium underline" href={`/orders/${delivery.order_id}`}>
                        {delivery.short_code}
                      </Link>{" "}
                      · {delivery.merchant_name}
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
          {data && data.couriers.length === 0 && data.deliveries.length === 0 ? (
            <p className="text-body-sm text-text-secondary">{t("empty")}</p>
          ) : null}
        </div>
      </div>
    </>
  );
}

function Legend() {
  const t = useTranslations("liveMap");
  const items: [string, string][] = [
    [`var(${COLOURS.idle})`, t("legendIdle")],
    [`var(${COLOURS.busy})`, t("legendBusy")],
    [`var(${COLOURS.stale})`, t("legendStale")],
    [`var(${COLOURS.dropoff})`, t("legendDropoff")],
    [`var(${COLOURS.attention})`, t("legendAttention")],
    [`var(${COLOURS.pickup})`, t("legendPickup")],
  ];
  return (
    <ul className="flex flex-wrap gap-4 text-caption text-text-secondary">
      {items.map(([colour, label]) => (
        <li key={label} className="flex items-center gap-1">
          <span aria-hidden className="size-3 rounded-full" style={{ background: colour }} />
          {label}
        </li>
      ))}
    </ul>
  );
}

function MapView({ tileHost, data }: { tileHost: string; data: LiveMapData | undefined }) {
  const t = useTranslations("liveMap");
  const tMap = useTranslations("map");
  const tStatus = useTranslations("orderStatus");
  const tVehicle = useTranslations("vehicle");
  const router = useRouter();
  const container = useRef<HTMLDivElement>(null);
  const handle = useLeaflet(container, tileHost, tMap("attribution"));
  const fitted = useRef(false);

  useEffect(() => {
    if (!handle || !data) return;
    const { L, map } = handle;
    const colours = tokenColours();
    const layer = L.layerGroup().addTo(map);
    const bounds: [number, number][] = [];

    for (const delivery of data.deliveries) {
      const drop: [number, number] = [delivery.dropoff.latitude, delivery.dropoff.longitude];
      bounds.push(drop);
      const open = () => {
        router.push(`/orders/${delivery.order_id}`);
      };
      const popup = popupContent([
        { text: delivery.short_code, href: `/orders/${delivery.order_id}`, onClick: open, strong: true },
        { text: delivery.merchant_name },
        { text: tStatus(delivery.status) },
        ...(delivery.needs_attention ? [{ text: t("needsAttention") }] : []),
      ]);
      if (delivery.pickup) {
        const pick: [number, number] = [delivery.pickup.latitude, delivery.pickup.longitude];
        L.polyline([pick, drop], { color: colours.pickup, weight: 1, dashArray: "4 4", opacity: 0.6 }).addTo(layer);
        L.circleMarker(pick, { radius: 4, color: colours.pickup, fillOpacity: 0.8, weight: 1 })
          .bindPopup(popup)
          .addTo(layer);
      }
      L.circleMarker(drop, {
        radius: 7,
        color: delivery.needs_attention ? colours.attention : colours.dropoff,
        fillOpacity: 0.8,
        weight: 2,
      })
        .bindPopup(popup)
        .addTo(layer);
    }

    for (const courier of data.couriers) {
      const point: [number, number] = [courier.latitude, courier.longitude];
      bounds.push(point);
      const colour = !courier.location_fresh
        ? colours.stale
        : courier.active_order_id
          ? colours.busy
          : colours.idle;
      const orderId = courier.active_order_id;
      const lines = [
        {
          text: courier.full_name,
          href: `/couriers/${courier.id}`,
          onClick: () => {
            router.push(`/couriers/${courier.id}`);
          },
          strong: true,
        },
        { text: tVehicle(courier.vehicle_type) },
        { text: t("seenAt", { time: formatDateTime(courier.last_location_at) }) },
      ];
      if (orderId && courier.active_order_short_code) {
        lines.push({
          text: t("carrying", { code: courier.active_order_short_code }),
          href: `/orders/${orderId}`,
          onClick: () => {
            router.push(`/orders/${orderId}`);
          },
          strong: false,
        });
      }
      L.circleMarker(point, { radius: 8, color: colour, fillColor: colour, fillOpacity: 0.9, weight: 2 })
        .bindTooltip(courier.full_name)
        .bindPopup(popupContent(lines))
        .addTo(layer);
    }

    if (!fitted.current && bounds.length > 0) {
      fitted.current = true;
      map.fitBounds(L.latLngBounds(bounds), { padding: [32, 32], maxZoom: 15 });
    }
    return () => {
      layer.remove();
    };
  }, [handle, data, router, t, tStatus, tVehicle]);

  return (
    <div
      ref={container}
      role="region"
      aria-label={t("mapLabel")}
      className="z-0 h-[32rem] w-full overflow-hidden rounded-card border border-border bg-surface-2"
    />
  );
}
