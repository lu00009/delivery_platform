"use client";

import { createContext, useContext } from "react";

export interface SiteConfig {
  /** Leaflet tile URL template on one of MAP_TILE_HOSTS (the CSP allows only those). */
  mapTileUrl: string;
  googleClientId: string;
}

export const SiteConfigContext = createContext<SiteConfig>({
  mapTileUrl: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
  googleClientId: "",
});

export function useSiteConfig(): SiteConfig {
  return useContext(SiteConfigContext);
}
