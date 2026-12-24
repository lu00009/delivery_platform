"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Card, CardContent } from "@adamago/ui/components/card";
import { Input } from "@adamago/ui/components/input";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Eraser, Undo2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { type SubmitEvent, useEffect, useRef, useState } from "react";

import { ActionDialog } from "@/components/action-dialog";
import { Field } from "@/components/form-dialog";
import { popupContent, useLeaflet } from "@/components/map/use-leaflet";
import { PageHeader } from "@/components/page-header";
import { DetailSkeleton, QueryError } from "@/components/query-state";
import { api } from "@/lib/api";

import { distinctVertices, type LatLng, ringToVertices, toPolygon } from "./zone-geometry";

type Zone = Schemas["ZoneOut"];

const NAME_MAX = 100;
/** The API pages at 50: enough for a city's zones, shown as context while drawing. */
const OTHER_ZONES_PAGE_SIZE = 50;

/** Create (`id` = "new") or edit a delivery zone, drawing its outline on the map. */
export function ZoneEditor({ id, tileHost }: { id: string; tileHost: string | null }) {
  const isNew = id === "new";
  const query = useQuery({
    queryKey: ["admin", "zones", "detail", id],
    queryFn: () => unwrap(api.GET("/api/v1/admin/zones/{zone_id}", { params: { path: { zone_id: id } } })),
    enabled: !isNew,
  });
  if (!isNew && query.isPending) return <DetailSkeleton />;
  if (!isNew && query.isError) return <QueryError error={query.error} onRetry={() => void query.refetch()} />;
  return <ZoneForm key={query.data?.updated_at ?? "new"} zone={query.data ?? null} tileHost={tileHost} />;
}

function ZoneForm({ zone, tileHost }: { zone: Zone | null; tileHost: string | null }) {
  const t = useTranslations("zones");
  const router = useRouter();
  const client = useQueryClient();
  const [name, setName] = useState(zone?.name ?? "");
  const [active, setActive] = useState(zone?.is_active ?? true);
  const [vertices, setVertices] = useState<LatLng[]>(() => ringToVertices(zone?.polygon.coordinates[0] ?? []));
  const holes = zone?.polygon.coordinates.slice(1) ?? [];
  const [errors, setErrors] = useState<{ name: string | null; shape: string | null }>({ name: null, shape: null });

  const save = useMutation({
    mutationFn: () => {
      const polygon = toPolygon(vertices, holes);
      return zone
        ? unwrap(
            api.PATCH("/api/v1/admin/zones/{zone_id}", {
              params: { path: { zone_id: zone.id } },
              body: { name: name.trim(), is_active: active, polygon },
            }),
          )
        : unwrap(api.POST("/api/v1/admin/zones", { body: { name: name.trim(), is_active: active, polygon } }));
    },
    onSuccess: async (saved) => {
      toast.success(t("saved"));
      await client.invalidateQueries({ queryKey: ["admin", "zones"] });
      if (!zone) router.replace(`/zones/${saved.id}`);
    },
  });
  const remove = useMutation({
    mutationFn: () =>
      unwrap(api.DELETE("/api/v1/admin/zones/{zone_id}", { params: { path: { zone_id: zone?.id ?? "" } } })),
    onSuccess: async () => {
      toast.success(t("deleted"));
      await client.invalidateQueries({ queryKey: ["admin", "zones"] });
      router.replace("/zones");
    },
  });

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const next = {
      name: name.trim() ? null : t("nameRequired"),
      shape: distinctVertices(vertices) < 3 ? t("shapeRequired") : null,
    };
    setErrors(next);
    if (next.name || next.shape) return;
    save.mutate();
  }

  return (
    <>
      <Link href="/zones" className="inline-flex items-center gap-1 text-body-sm text-text-secondary hover:underline">
        <ArrowLeft aria-hidden className="size-4" />
        {t("back")}
      </Link>
      <PageHeader
        title={zone ? zone.name : t("new")}
        actions={
          zone ? (
            <ActionDialog
              title={t("deleteTitle", { name: zone.name })}
              description={t("deleteBody")}
              confirmLabel={t("delete")}
              destructive
              pending={remove.isPending}
              onConfirm={() => remove.mutateAsync()}
              trigger={(open) => (
                <Button variant="destructive" onClick={open}>
                  {t("delete")}
                </Button>
              )}
            />
          ) : null
        }
      />
      <form noValidate onSubmit={submit} className="flex flex-col gap-4">
        <Card>
          <CardContent className="grid gap-4 pt-6 sm:grid-cols-2">
            <Field label={t("name")} error={errors.name}>
              {(props) => (
                <Input
                  {...props}
                  maxLength={NAME_MAX}
                  value={name}
                  onChange={(event) => {
                    setName(event.target.value);
                  }}
                />
              )}
            </Field>
            <label className="flex items-center gap-3 self-end pb-3 text-body-sm">
              <input
                type="checkbox"
                className="size-5"
                checked={active}
                onChange={(event) => {
                  setActive(event.target.checked);
                }}
              />
              {t("activeLabel")}
            </label>
          </CardContent>
        </Card>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-body-sm text-text-secondary">{t("drawHelp")}</p>
          <div className="flex gap-2">
            <Button
              type="button"
              size="sm"
              variant="ghost"
              disabled={vertices.length === 0}
              onClick={() => {
                setVertices(vertices.slice(0, -1));
              }}
            >
              <Undo2 aria-hidden />
              {t("undo")}
            </Button>
            <Button
              type="button"
              size="sm"
              variant="ghost"
              disabled={vertices.length === 0}
              onClick={() => {
                setVertices([]);
              }}
            >
              <Eraser aria-hidden />
              {t("clear")}
            </Button>
          </div>
        </div>
        {tileHost ? (
          <PolygonMap tileHost={tileHost} zoneId={zone?.id ?? null} vertices={vertices} onChange={setVertices} />
        ) : (
          <p className="rounded-card border border-border bg-surface shadow-card p-6 text-body-sm">{t("noTiles")}</p>
        )}
        <p className="text-caption text-text-secondary">
          {t("cornerCount", { count: vertices.length })}
          {holes.length > 0 ? ` · ${t("holesKept", { count: holes.length })}` : ""}
        </p>
        {errors.shape ? (
          <p role="alert" className="text-body-sm text-error">
            {errors.shape}
          </p>
        ) : null}
        <div className="flex justify-end">
          <Button type="submit" disabled={save.isPending}>
            {zone ? t("save") : t("create")}
          </Button>
        </div>
      </form>
    </>
  );
}

function PolygonMap({
  tileHost,
  zoneId,
  vertices,
  onChange,
}: {
  tileHost: string;
  zoneId: string | null;
  vertices: LatLng[];
  onChange: (vertices: LatLng[]) => void;
}) {
  const t = useTranslations("zones");
  const tMap = useTranslations("map");
  const container = useRef<HTMLDivElement>(null);
  const handle = useLeaflet(container, tileHost, tMap("attribution"));
  // Map handlers read the latest vertices without re-binding on every change.
  const latest = useRef({ vertices, onChange });
  useEffect(() => {
    latest.current = { vertices, onChange };
  });
  const fitted = useRef(false);

  const others = useQuery({
    queryKey: ["admin", "zones", "list", "all"],
    queryFn: () =>
      unwrap(api.GET("/api/v1/admin/zones", { params: { query: { page_size: OTHER_ZONES_PAGE_SIZE } } })),
  });

  // Click on the map: add a corner at the end of the outline.
  useEffect(() => {
    if (!handle) return;
    const add = (event: { latlng: { lat: number; lng: number } }) => {
      const { vertices: current, onChange: change } = latest.current;
      change([...current, [event.latlng.lat, event.latlng.lng]]);
    };
    handle.map.on("click", add);
    return () => {
      handle.map.off("click", add);
    };
  }, [handle]);

  // The other zones, faded, for context.
  useEffect(() => {
    if (!handle || !others.data) return;
    const { L, map } = handle;
    const layer = L.layerGroup().addTo(map);
    for (const zone of others.data.items) {
      if (zone.id === zoneId) continue;
      const rings = zone.polygon.coordinates.map((ring) => ring.map(([lng = 0, lat = 0]) => [lat, lng] as LatLng));
      L.polygon(rings, { color: "#888", weight: 1, fillOpacity: 0.08, interactive: true })
        .bindPopup(popupContent([{ text: zone.name, strong: true }]))
        .addTo(layer);
    }
    return () => {
      layer.remove();
    };
  }, [handle, others.data, zoneId]);

  // The outline being drawn: a polygon plus a draggable handle per corner (click one to remove it).
  useEffect(() => {
    if (!handle) return;
    const { L, map } = handle;
    const layer = L.layerGroup().addTo(map);
    if (vertices.length > 1) {
      L.polygon(vertices, { color: "#1d4ed8", weight: 2, fillOpacity: 0.15, interactive: false }).addTo(layer);
    }
    vertices.forEach((vertex, index) => {
      const marker = L.marker(vertex, {
        draggable: true,
        keyboard: true,
        title: t("cornerTitle", { number: index + 1 }),
        icon: L.divIcon({
          className: "",
          html: '<span style="display:block;width:14px;height:14px;border-radius:9999px;background:#fff;border:3px solid #1d4ed8"></span>',
          iconSize: [14, 14],
          iconAnchor: [7, 7],
        }),
      });
      marker.on("dragend", () => {
        const { lat, lng } = marker.getLatLng();
        const next = [...latest.current.vertices];
        next[index] = [lat, lng];
        latest.current.onChange(next);
      });
      marker.on("click", (event) => {
        L.DomEvent.stopPropagation(event);
        latest.current.onChange(latest.current.vertices.filter((_, i) => i !== index));
      });
      marker.addTo(layer);
    });
    if (!fitted.current && vertices.length > 2) {
      fitted.current = true;
      map.fitBounds(L.latLngBounds(vertices), { padding: [32, 32] });
    }
    return () => {
      layer.remove();
    };
  }, [handle, vertices, t]);

  return (
    <div
      ref={container}
      role="application"
      aria-label={t("mapLabel")}
      className="z-0 h-[32rem] w-full cursor-crosshair overflow-hidden rounded-card border border-border bg-surface-2"
    />
  );
}
