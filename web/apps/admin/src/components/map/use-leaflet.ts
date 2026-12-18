"use client";

import "leaflet/dist/leaflet.css";

import type * as Leaflet from "leaflet";
import { type RefObject, useEffect, useState } from "react";

/** Adama city centre: the default view. */
export const ADAMA: [number, number] = [8.5409, 39.2696];
const DEFAULT_ZOOM = 13;
const MAX_ZOOM = 19;

export interface LeafletHandle {
  L: typeof Leaflet;
  map: Leaflet.Map;
}

/**
 * A Leaflet map in `container`, with OSM-style tiles from `tileHost` (a host
 * the CSP allows). Leaflet touches `window` when imported, so it is loaded
 * in the browser only; null until then.
 */
export function useLeaflet(container: RefObject<HTMLDivElement | null>, tileHost: string, attribution: string) {
  const [handle, setHandle] = useState<LeafletHandle | null>(null);

  useEffect(() => {
    let cancelled = false;
    let map: Leaflet.Map | null = null;
    void import("leaflet").then((module) => {
      const L = (module as { default?: typeof Leaflet }).default ?? module;
      if (cancelled || !container.current) return;
      map = L.map(container.current, { center: ADAMA, zoom: DEFAULT_ZOOM });
      L.tileLayer(`${tileHost}/{z}/{x}/{y}.png`, { maxZoom: MAX_ZOOM, attribution }).addTo(map);
      setHandle({ L, map });
    });
    return () => {
      cancelled = true;
      map?.remove();
      setHandle(null);
    };
  }, [container, tileHost, attribution]);

  return handle;
}

/** A DOM node for a popup: text is set with textContent (names come from users). */
export function popupContent(lines: { text: string; href?: string; onClick?: () => void; strong?: boolean }[]): HTMLElement {
  const root = document.createElement("div");
  root.className = "flex flex-col gap-1 text-body-sm";
  for (const line of lines) {
    let element: HTMLElement;
    if (line.href) {
      const anchor = document.createElement("a");
      anchor.href = line.href;
      anchor.className = "underline";
      if (line.onClick) {
        const go = line.onClick;
        anchor.addEventListener("click", (event) => {
          event.preventDefault();
          go();
        });
      }
      element = anchor;
    } else {
      element = document.createElement("span");
    }
    element.textContent = line.text;
    if (line.strong) element.style.fontWeight = "600";
    root.append(element);
  }
  return root;
}
