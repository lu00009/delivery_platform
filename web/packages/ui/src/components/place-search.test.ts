import { NextIntlClientProvider } from "next-intl";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import en from "../../messages/en.json";
import type { Place } from "../lib/places";
import { PlaceList } from "./place-search";

const HOTEL: Place = {
  name: "Ras Hotel",
  area: "Adama",
  lat: 8.54,
  lng: 39.26,
  source: "landmark",
  category: "hotel",
  in_zone: true,
};
const FAR: Place = { ...HOTEL, name: "Far Hotel", area: null, lat: 9.03, in_zone: false };

function render(places: Place[], attribution: string | null): string {
  const list = createElement(PlaceList, { label: "Places found", places, attribution, onSelect: () => undefined });
  const provider = { locale: "en", messages: en, children: list };
  return renderToStaticMarkup(createElement(NextIntlClientProvider, provider));
}

describe("PlaceList", () => {
  it("greys places outside the delivery area and says why", () => {
    const [inside, outside] = render([HOTEL, FAR], null).split("</li>");
    expect(inside).toContain("Ras Hotel");
    expect(inside).not.toMatch(/disabled=|Outside delivery area/);
    expect(outside).toContain("Far Hotel");
    expect(outside).toContain("Outside delivery area");
    expect(outside).toContain('disabled=""');
  });

  it("credits the outside provider", () => {
    expect(render([HOTEL], "© OpenStreetMap contributors")).toContain("© OpenStreetMap contributors");
  });
});
