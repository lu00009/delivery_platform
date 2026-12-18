"use client";

import { useLocale } from "next-intl";

import { distanceMetres, DEFAULT_LOCATION } from "@/lib/location";
import { formatDistance } from "@/lib/format";

import { useDeliveryLocation } from "./address-picker";

/** Distance from the chosen location, computed here: the page itself is cached for everyone. */
export function MerchantDistance({ lat, lng }: { lat: number; lng: number }) {
  const locale = useLocale();
  const location = useDeliveryLocation() ?? DEFAULT_LOCATION;
  return <span>{formatDistance(distanceMetres(location, { lat, lng }), locale)}</span>;
}
