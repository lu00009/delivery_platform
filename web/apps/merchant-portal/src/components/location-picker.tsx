"use client";

import { IconButton } from "@adamago/ui/components/icon-button";
import { FieldError } from "@adamago/ui/components/field";
import { PlaceSearch } from "@adamago/ui/components/place-search";
import { useInZone, usePinName } from "@adamago/ui/lib/use-places";
import { Button } from "@adamago/ui/components/button";
import { LocateFixed, MapPin, Minus, Plus } from "lucide-react";
import { useTranslations } from "next-intl";
import { type PointerEvent, useEffect, useRef, useState } from "react";

import { api } from "@/lib/api";

const TILE = 256;
const MIN_ZOOM = 12;
const MAX_ZOOM = 18;
/** Central Adama, where a new store's map starts. */
export const ADAMA = { latitude: 8.54, longitude: 39.27 };

/** World pixel coordinates (Web Mercator) of a point at `zoom`. */
function project(latitude: number, longitude: number, zoom: number) {
  const scale = TILE * 2 ** zoom;
  const rad = (latitude * Math.PI) / 180;
  return {
    x: ((longitude + 180) / 360) * scale,
    y: ((1 - Math.log(Math.tan(rad) + 1 / Math.cos(rad)) / Math.PI) / 2) * scale,
  };
}

function unproject(x: number, y: number, zoom: number) {
  const scale = TILE * 2 ** zoom;
  const n = Math.PI - (2 * Math.PI * y) / scale;
  return {
    latitude: (180 / Math.PI) * Math.atan(0.5 * (Math.exp(n) - Math.exp(-n))),
    longitude: (x / scale) * 360 - 180,
  };
}

export interface LatLng {
  latitude: number;
  longitude: number;
}

/**
 * Search for a place, drag to move the map, click (or Enter on the map) to put the pin, buttons to
 * zoom and to use the device's position. Plain tile images from `tileHost`, no
 * map library.
 */
export function LocationPicker({
  value,
  onChange,
  tileHost,
  merchantId,
  onPlace,
}: {
  value: LatLng | null;
  onChange: (value: LatLng) => void;
  tileHost: string;
  /** Recent places are kept per store. */
  merchantId: string;
  /** The name of a place chosen from the search (its point goes to `onChange`). */
  onPlace?: (name: string) => void;
}) {
  const t = useTranslations("map");
  const tPlaces = useTranslations("places");
  const picked = value ? { lat: value.latitude, lng: value.longitude } : null;
  const pinName = usePinName(api, picked);
  const inZone = useInZone(api, picked);
  const box = useRef<HTMLDivElement>(null);
  const [zoom, setZoom] = useState(16);
  const [center, setCenter] = useState<LatLng>(value ?? ADAMA);
  const [locating, setLocating] = useState(false);
  const [geoError, setGeoError] = useState(false);
  const drag = useRef<{ x: number; y: number; moved: boolean } | null>(null);
  const width = 640;
  const height = 320;
  const [boxWidth, setBoxWidth] = useState(width);
  useEffect(() => {
    const element = box.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => {
      if (entry && entry.contentRect.width > 0) setBoxWidth(entry.contentRect.width);
    });
    observer.observe(element);
    return () => {
      observer.disconnect();
    };
  }, []);
  // Map pixels per screen pixel: the map is drawn 640 wide and scaled to the box.
  const scale = width / boxWidth;

  const c = project(center.latitude, center.longitude, zoom);
  const left = c.x - width / 2;
  const top = c.y - height / 2;
  const tiles: { x: number; y: number }[] = [];
  const max = 2 ** zoom;
  for (let ty = Math.floor(top / TILE); ty <= Math.floor((top + height) / TILE); ty += 1) {
    for (let tx = Math.floor(left / TILE); tx <= Math.floor((left + width) / TILE); tx += 1) {
      if (ty >= 0 && ty < max) tiles.push({ x: tx, y: ty });
    }
  }
  const pin = value ? project(value.latitude, value.longitude, zoom) : null;

  function onPointerDown(event: PointerEvent<HTMLDivElement>) {
    event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = { x: event.clientX, y: event.clientY, moved: false };
  }
  function onPointerMove(event: PointerEvent<HTMLDivElement>) {
    const start = drag.current;
    if (!start) return;
    const dx = (event.clientX - start.x) * scale;
    const dy = (event.clientY - start.y) * scale;
    if (!start.moved && Math.hypot(dx, dy) < 4) return;
    start.moved = true;
    drag.current = { x: event.clientX, y: event.clientY, moved: true };
    setCenter(unproject(c.x - dx, c.y - dy, zoom));
  }
  function onPointerUp(event: PointerEvent<HTMLDivElement>) {
    const start = drag.current;
    drag.current = null;
    if (!start || start.moved || !box.current) return;
    const rect = box.current.getBoundingClientRect();
    const x = left + (event.clientX - rect.left) * scale;
    const y = top + (event.clientY - rect.top) * scale;
    onChange(unproject(x, y, zoom));
  }

  function locate() {
    setGeoError(false);
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (position) => {
        const point = { latitude: position.coords.latitude, longitude: position.coords.longitude };
        setCenter(point);
        setZoom(17);
        onChange(point);
        setLocating(false);
      },
      () => {
        setGeoError(true);
        setLocating(false);
      },
      { enableHighAccuracy: true, timeout: 10_000 },
    );
  }

  return (
    <figure className="flex flex-col gap-2">
      <PlaceSearch
        api={api}
        near={{ lat: center.latitude, lng: center.longitude }}
        userId={merchantId}
        onSelect={(place) => {
          const point = { latitude: place.lat, longitude: place.lng };
          setCenter(point);
          setZoom(17);
          onChange(point);
          onPlace?.(place.name);
        }}
      />
      <div
        ref={box}
        role="application"
        aria-label={t("pickerLabel")}
        tabIndex={0}
        onKeyDown={(event) => {
          if (event.key === "Enter") onChange(center);
        }}
        className="relative w-full cursor-crosshair touch-none select-none overflow-hidden rounded-card border border-border bg-surface-2"
        style={{ aspectRatio: `${width} / ${height}` }}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
      >
        <div className="absolute inset-0 origin-top-left" style={{ width, height, transform: `scale(${1 / scale})` }}>
          {tiles.map(({ x, y }) => (
            // Map tiles: plain images, not worth next/image's optimisation.
            // eslint-disable-next-line @next/next/no-img-element
            <img
              key={`${zoom}/${x}/${y}`}
              src={`${tileHost}/${zoom}/${((x % max) + max) % max}/${y}.png`}
              alt=""
              draggable={false}
              width={TILE}
              height={TILE}
              className="absolute max-w-none"
              style={{ left: x * TILE - left, top: y * TILE - top }}
            />
          ))}
          {pin ? (
            <MapPin
              aria-hidden
              className="absolute size-8 -translate-x-1/2 -translate-y-full fill-error text-surface drop-shadow"
              style={{ left: pin.x - left, top: pin.y - top }}
            />
          ) : null}
        </div>
        <div className="absolute right-2 top-2 flex flex-col gap-1">
          <IconButton
            variant="secondary"
            label={t("zoomIn")}
            disabled={zoom >= MAX_ZOOM}
            onPointerDown={(event) => {
              event.stopPropagation();
            }}
            onClick={() => {
              setZoom((z) => Math.min(MAX_ZOOM, z + 1));
            }}
          >
            <Plus aria-hidden />
          </IconButton>
          <IconButton
            variant="secondary"
            label={t("zoomOut")}
            disabled={zoom <= MIN_ZOOM}
            onPointerDown={(event) => {
              event.stopPropagation();
            }}
            onClick={() => {
              setZoom((z) => Math.max(MIN_ZOOM, z - 1));
            }}
          >
            <Minus aria-hidden />
          </IconButton>
        </div>
      </div>
      <figcaption className="flex flex-wrap items-center justify-between gap-2 text-caption text-text-secondary">
        <span aria-live="polite">
          {pinName ? `${pinName} · ` : ""}
          {value ? t("picked", { lat: value.latitude.toFixed(5), lng: value.longitude.toFixed(5) }) : t("notPicked")}
        </span>
        <span>{t("attribution")}</span>
      </figcaption>
      {inZone === false ? <FieldError>{tPlaces("outsidePin")}</FieldError> : null}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="button" size="sm" variant="secondary" onClick={locate} disabled={locating}>
          <LocateFixed aria-hidden />
          {t("useMyLocation")}
        </Button>
        {geoError ? (
          <FieldError>
            {t("locationFailed")}
          </FieldError>
        ) : null}
      </div>
    </figure>
  );
}
