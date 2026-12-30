// Place search shared by the address pickers: types, recent places, icons.
import type { Schemas } from "@adamago/api-client";
import {
  Banknote,
  BedDouble,
  Bus,
  Church,
  GraduationCap,
  History,
  Hospital,
  House,
  Landmark,
  type LucideIcon,
  MapPin,
  MapPinned,
  School,
  Store,
  TrainFront,
} from "lucide-react";

export type Place = Schemas["FoundPlaceOut"];
export type LandmarkCategory = Schemas["LandmarkCategory"];

export interface Point {
  lat: number;
  lng: number;
}

/** Wait this long after the last keystroke before searching. */
export const PLACE_SEARCH_DELAY_MS = 300;
/** The API needs at least this many characters. */
export const PLACE_QUERY_MIN = 2;
export const PLACE_QUERY_MAX = 100;
export const RECENT_PLACES_MAX = 5;

const CATEGORY_ICONS: Record<LandmarkCategory, LucideIcon> = {
  university: GraduationCap,
  school: School,
  hospital: Hospital,
  bus_station: Bus,
  train_station: TrainFront,
  hotel: BedDouble,
  market: Store,
  government_office: Landmark,
  bank: Banknote,
  place_of_worship: Church,
  area: MapPinned,
  other: MapPin,
};

export function placeIcon(place: Pick<Place, "category" | "source">): LucideIcon {
  if (place.source === "saved_address") return House;
  if (place.source === "recent") return History;
  return place.category ? CATEGORY_ICONS[place.category] : MapPin;
}

function isPlace(value: unknown): value is Place {
  if (typeof value !== "object" || value === null) return false;
  const { name, area, lat, lng, source, category, in_zone } = value as Record<string, unknown>;
  return (
    typeof name === "string" &&
    (area === null || typeof area === "string") &&
    typeof lat === "number" &&
    typeof lng === "number" &&
    typeof source === "string" &&
    (category === null || (typeof category === "string" && category in CATEGORY_ICONS)) &&
    typeof in_zone === "boolean"
  );
}

/** The stored recent places; none when the stored text is missing or not ours. */
export function parseRecentPlaces(raw: string | null): Place[] {
  if (!raw) return [];
  try {
    const value: unknown = JSON.parse(raw);
    return Array.isArray(value) ? value.filter(isPlace).slice(0, RECENT_PLACES_MAX) : [];
  } catch {
    return [];
  }
}

/** `place` first, then the others, without the same point twice. */
export function addRecentPlace(recent: Place[], place: Place): Place[] {
  return [place, ...recent.filter((p) => p.lat !== place.lat || p.lng !== place.lng)].slice(0, RECENT_PLACES_MAX);
}
