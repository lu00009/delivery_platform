// The delivery location chosen in the header (browser geolocation or a map
// pin). Anonymous users keep it only in this cookie; it is not a secret, so
// browser code writes it. The proxy reads it to render the home page for it.

export const LOCATION_COOKIE = "ag_loc";
export const LOCATION_COOKIE_MAX_AGE = 60 * 60 * 24 * 365;

export interface DeliveryLocation {
  lat: number;
  lng: number;
  /** What the user typed or picked ("Home", a saved address' text); optional. */
  label?: string;
}

/** Central Adama (the seed's merchants and the default zone are around it). */
export const DEFAULT_LOCATION: DeliveryLocation = { lat: 8.5414, lng: 39.2689 };

function isCoordinate(value: unknown, limit: number): value is number {
  return typeof value === "number" && Number.isFinite(value) && Math.abs(value) <= limit;
}

/** The cookie's value, or null when it is missing or not ours. */
export function parseLocation(raw: string | undefined | null): DeliveryLocation | null {
  if (!raw) return null;
  try {
    const value: unknown = JSON.parse(decodeURIComponent(raw));
    if (typeof value !== "object" || value === null) return null;
    const { lat, lng, label } = value as Record<string, unknown>;
    if (!isCoordinate(lat, 90) || !isCoordinate(lng, 180)) return null;
    return typeof label === "string" && label ? { lat, lng, label: label.slice(0, 120) } : { lat, lng };
  } catch {
    return null;
  }
}

export function serializeLocation(location: DeliveryLocation): string {
  return encodeURIComponent(JSON.stringify(location));
}

/** Browser only: store the location for the proxy and for client components. */
export function saveLocationCookie(location: DeliveryLocation): void {
  document.cookie = `${LOCATION_COOKIE}=${serializeLocation(location)}; path=/; max-age=${LOCATION_COOKIE_MAX_AGE}; samesite=lax`;
}

/** Browser only. */
export function readLocationCookie(): DeliveryLocation | null {
  const entry = document.cookie.split("; ").find((part) => part.startsWith(`${LOCATION_COOKIE}=`));
  return parseLocation(entry?.slice(LOCATION_COOKIE.length + 1));
}

/**
 * The home page is cached (ISR) per ~110 m cell: coordinates rounded to three
 * decimals, written as a path segment "8.541,39.269" ("default" for Adama).
 */
export const DEFAULT_CELL = "default";

export function locationCell(location: DeliveryLocation | null): string {
  if (!location) return DEFAULT_CELL;
  return `${location.lat.toFixed(3)},${location.lng.toFixed(3)}`;
}

export function parseCell(cell: string): DeliveryLocation | null {
  if (cell === DEFAULT_CELL) return DEFAULT_LOCATION;
  const match = /^(-?\d{1,2}\.\d{3}),(-?\d{1,3}\.\d{3})$/.exec(decodeURIComponent(cell));
  if (!match) return null;
  const lat = Number(match[1]);
  const lng = Number(match[2]);
  return isCoordinate(lat, 90) && isCoordinate(lng, 180) ? { lat, lng } : null;
}

/** Straight-line distance in metres (for a merchant page, computed in the browser). */
export function distanceMetres(a: DeliveryLocation, b: DeliveryLocation): number {
  const rad = Math.PI / 180;
  const dLat = (b.lat - a.lat) * rad;
  const dLng = (b.lng - a.lng) * rad;
  const h =
    Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(dLng / 2) ** 2;
  return Math.round(2 * 6_371_000 * Math.asin(Math.sqrt(h)));
}
