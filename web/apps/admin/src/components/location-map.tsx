"use client";

import { MapPin } from "lucide-react";
import { useTranslations } from "next-intl";

const TILE_SIZE = 256;
const ZOOM = 16;
/** Tiles left and right of the centre: a page-wide card (max 80rem) has no blank sides. */
const COLUMNS = [-3, -2, -1, 0, 1, 2, 3];
const ROWS = [-1, 0, 1];

/** Fractional OSM tile coordinates of a point (Web Mercator). */
function tileXY(latitude: number, longitude: number, zoom: number): { x: number; y: number } {
  const scale = 2 ** zoom;
  const x = ((longitude + 180) / 360) * scale;
  const rad = (latitude * Math.PI) / 180;
  const y = ((1 - Math.log(Math.tan(rad) + 1 / Math.cos(rad)) / Math.PI) / 2) * scale;
  return { x, y };
}

/**
 * A pin on a block of map tiles centred on the point: no map library,
 * the tiles are plain images from `tileHost` (allowed by the CSP).
 */
export function LocationMap({
  latitude,
  longitude,
  tileHost,
  label,
}: {
  latitude: number;
  longitude: number;
  tileHost: string;
  label: string;
}) {
  const t = useTranslations("map");
  const { x, y } = tileXY(latitude, longitude, ZOOM);
  const centreX = Math.floor(x);
  const centreY = Math.floor(y);
  // Offset of the point inside the centre tile, in pixels.
  const offsetX = (x - centreX) * TILE_SIZE;
  const offsetY = (y - centreY) * TILE_SIZE;
  const tiles = ROWS.flatMap((dy) => COLUMNS.map((dx) => ({ dx, dy })));
  const osm = `https://www.openstreetmap.org/?mlat=${latitude}&mlon=${longitude}#map=17/${latitude}/${longitude}`;

  return (
    <figure className="flex flex-col gap-2">
      <div className="relative h-72 w-full overflow-hidden rounded-card border border-border bg-surface-2">
        <div
          className="absolute left-1/2 top-1/2"
          style={{ transform: `translate(${-offsetX}px, ${-offsetY}px)` }}
        >
          {tiles.map(({ dx, dy }) => (
            // Map tiles: plain images, not worth next/image's optimisation.
            // eslint-disable-next-line @next/next/no-img-element
            <img
              key={`${dx},${dy}`}
              src={`${tileHost}/${ZOOM}/${centreX + dx}/${centreY + dy}.png`}
              alt=""
              // Tiles outside the box (narrow screens) are never fetched.
              loading="lazy"
              width={TILE_SIZE}
              height={TILE_SIZE}
              className="absolute max-w-none"
              style={{ left: dx * TILE_SIZE, top: dy * TILE_SIZE }}
            />
          ))}
        </div>
        <MapPin
          aria-hidden
          className="absolute left-1/2 top-1/2 size-8 -translate-x-1/2 -translate-y-full fill-error text-surface drop-shadow"
        />
      </div>
      <figcaption className="flex flex-wrap justify-between gap-2 text-caption text-text-secondary">
        <span>
          {label} · {latitude.toFixed(5)}, {longitude.toFixed(5)}
        </span>
        <span>
          <a className="underline" href={osm} target="_blank" rel="noopener noreferrer">
            {t("openInOsm")}
          </a>{" "}
          · {t("attribution")}
        </span>
      </figcaption>
    </figure>
  );
}
