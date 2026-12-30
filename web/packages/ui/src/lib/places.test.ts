import { MapPin } from "lucide-react";
import { describe, expect, it } from "vitest";

import { addRecentPlace, parseRecentPlaces, type Place, placeIcon, RECENT_PLACES_MAX } from "./places";

function place(name: string, lat = 8.54, overrides: Partial<Place> = {}): Place {
  return { name, area: "Adama", lat, lng: 39.27, source: "landmark", category: "hotel", in_zone: true, ...overrides };
}

describe("recent places", () => {
  it("puts the newest first, once, and keeps a few", () => {
    let recent: Place[] = [];
    for (let i = 0; i < 7; i += 1) recent = addRecentPlace(recent, place(`P${String(i)}`, 8 + i / 10));
    expect(recent.map((p) => p.name)).toEqual(["P6", "P5", "P4", "P3", "P2"]);
    expect(recent).toHaveLength(RECENT_PLACES_MAX);
    expect(addRecentPlace(recent, place("P4 again", 8.4)).map((p) => p.name)).toEqual(["P4 again", "P6", "P5", "P3", "P2"]);
  });

  it("reads back what it stored and ignores anything else", () => {
    const stored = [place("Ras Hotel"), place("Home", 8.5, { source: "saved_address", category: null, area: null })];
    expect(parseRecentPlaces(JSON.stringify(stored))).toEqual(stored);
    expect(parseRecentPlaces(null)).toEqual([]);
    expect(parseRecentPlaces("{oops")).toEqual([]);
    expect(parseRecentPlaces(JSON.stringify([{ name: "x" }, null, place("Ras Hotel")]))).toEqual([place("Ras Hotel")]);
  });
});

describe("placeIcon", () => {
  it("tells sources and categories apart", () => {
    const icons = [
      placeIcon({ source: "landmark", category: "hospital" }),
      placeIcon({ source: "landmark", category: "bus_station" }),
      placeIcon({ source: "saved_address", category: null }),
      placeIcon({ source: "recent", category: null }),
      placeIcon({ source: "geocoder", category: null }),
    ];
    expect(new Set(icons).size).toBe(icons.length);
    expect(icons.at(-1)).toBe(MapPin);
  });
});
