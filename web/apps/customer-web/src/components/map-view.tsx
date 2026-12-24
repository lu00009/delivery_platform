"use client";

import "leaflet/dist/leaflet.css";

import { cn } from "@adamago/ui/lib/cn";
import type * as Leaflet from "leaflet";
import { useEffect, useRef } from "react";

import { useSiteConfig } from "./site-config";

export interface MapMarker {
  id: string;
  lat: number;
  lng: number;
  kind: "pin" | "home" | "merchant" | "courier";
  label: string;
}

// Circle markers: no image assets to bundle or allow in the CSP. Colours are
// design tokens: emerald for the delivery (its address and the courier), slate
// for the store.
const STYLE: Record<MapMarker["kind"], { radius: number; token: string }> = {
  pin: { radius: 10, token: "--ag-color-primary" },
  home: { radius: 9, token: "--ag-color-primary" },
  merchant: { radius: 8, token: "--ag-color-text" },
  courier: { radius: 10, token: "--ag-color-action" },
};

/** The marker's look now (SVG attributes, unlike CSS, cannot use var()). */
function markerStyle(kind: MapMarker["kind"]): Leaflet.CircleMarkerOptions {
  const { radius, token } = STYLE[kind];
  const css = getComputedStyle(document.documentElement);
  return {
    radius,
    color: css.getPropertyValue("--ag-color-surface").trim(),
    fillColor: css.getPropertyValue(token).trim(),
    fillOpacity: 1,
    weight: 3,
  };
}

/**
 * OpenStreetMap tiles with markers (Leaflet, loaded only where a map is shown).
 * With `onPick`, a click or tap moves the pin there.
 */
export function MapView({
  center,
  zoom = 15,
  markers,
  onPick,
  fit = false,
  className,
  label,
}: {
  center: { lat: number; lng: number };
  zoom?: number;
  markers: MapMarker[];
  onPick?: (point: { lat: number; lng: number }) => void;
  /** Keep every marker in view as they move (tracking). */
  fit?: boolean;
  className?: string;
  /** Accessible name of the map. */
  label: string;
}) {
  const { mapTileUrl } = useSiteConfig();
  const element = useRef<HTMLDivElement>(null);
  const map = useRef<Leaflet.Map | null>(null);
  const leaflet = useRef<typeof Leaflet | null>(null);
  const layer = useRef<Leaflet.LayerGroup | null>(null);
  const pick = useRef(onPick);
  const latest = useRef({ center, zoom, markers, fit });

  function draw() {
    const L = leaflet.current;
    if (!L || !map.current || !layer.current) return;
    layer.current.clearLayers();
    const { markers: current, fit: fitAll } = latest.current;
    for (const marker of current) {
      L.circleMarker([marker.lat, marker.lng], markerStyle(marker.kind))
        .bindTooltip(marker.label)
        .addTo(layer.current);
    }
    if (fitAll && current.length > 1) {
      map.current.fitBounds(L.latLngBounds(current.map((m) => [m.lat, m.lng])), {
        padding: [32, 32],
        maxZoom: 16,
      });
    }
  }

  useEffect(() => {
    let cancelled = false;
    void import("leaflet").then((L) => {
      if (cancelled || !element.current || map.current) return;
      leaflet.current = L;
      const { center: c, zoom: z } = latest.current;
      map.current = L.map(element.current, { zoomControl: true, attributionControl: true }).setView(
        [c.lat, c.lng],
        z,
      );
      L.tileLayer(mapTileUrl, {
        maxZoom: 19,
        attribution: "&copy; OpenStreetMap contributors",
      }).addTo(map.current);
      layer.current = L.layerGroup().addTo(map.current);
      map.current.on("click", (event: Leaflet.LeafletMouseEvent) => {
        pick.current?.({ lat: event.latlng.lat, lng: event.latlng.lng });
      });
      draw();
    });
    return () => {
      cancelled = true;
      map.current?.remove();
      map.current = null;
    };
  }, [mapTileUrl]);

  // After every render: the latest props for the map's handlers, then redraw.
  useEffect(() => {
    pick.current = onPick;
    latest.current = { center, zoom, markers, fit };
    draw();
  });

  useEffect(() => {
    if (!fit) map.current?.panTo([center.lat, center.lng]);
  }, [center.lat, center.lng, fit]);

  return (
    <div
      ref={element}
      role="region"
      aria-label={label}
      className={cn("z-0 h-64 w-full overflow-hidden rounded-card border border-border bg-surface-2", className)}
    />
  );
}
