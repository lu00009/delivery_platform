"use client";

import { choiceVariants } from "@adamago/ui/components/choice";
import { cn } from "@adamago/ui/lib/cn";
import { Dialog } from "@adamago/ui/components/dialog";
import { Field, FieldError } from "@adamago/ui/components/field";
import { unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { PlaceSearch } from "@adamago/ui/components/place-search";
import { useInZone, usePinName } from "@adamago/ui/lib/use-places";
import { useQuery } from "@tanstack/react-query";
import { Crosshair, MapPin } from "lucide-react";
import dynamic from "next/dynamic";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useId, useState, useSyncExternalStore } from "react";

import { browserApi } from "@/lib/browser-api";
import {
  DEFAULT_LOCATION,
  type DeliveryLocation,
  readLocationCookie,
  saveLocationCookie,
} from "@/lib/location";
import { useSession } from "@/lib/session";


const MapView = dynamic(() => import("./map-view").then((m) => m.MapView), { ssr: false });

/** The location cookie keeps this much of a name (lib/location.ts). */
const LABEL_MAX = 120;

const LOCATION_EVENT = "ag-location-change";

function subscribe(onChange: () => void): () => void {
  window.addEventListener(LOCATION_EVENT, onChange);
  return () => {
    window.removeEventListener(LOCATION_EVENT, onChange);
  };
}

let snapshot: { raw: string; value: DeliveryLocation | null } = { raw: "", value: null };

function readSnapshot(): DeliveryLocation | null {
  const raw = document.cookie;
  if (raw !== snapshot.raw) snapshot = { raw, value: readLocationCookie() };
  return snapshot.value;
}

/** The chosen delivery location (cookie), or null for the default (central Adama). */
export function useDeliveryLocation(): DeliveryLocation | null {
  return useSyncExternalStore(subscribe, readSnapshot, () => null);
}

export function setDeliveryLocation(location: DeliveryLocation): void {
  saveLocationCookie(location);
  window.dispatchEvent(new Event(LOCATION_EVENT));
}

/** Header button: where to deliver; opens the picker. */
export function AddressButton() {
  const t = useTranslations("location");
  const location = useDeliveryLocation();
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        onClick={() => {
          setOpen(true);
        }}
        className="flex min-h-control w-full min-w-0 items-center gap-2 overflow-hidden rounded-input px-1 text-left sm:px-2 text-body-sm hover:bg-surface-2"
      >
        <MapPin className="size-4 shrink-0 text-text-secondary" aria-hidden />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-caption font-normal text-text-secondary">{t("deliverTo")}</span>
          <span className="block truncate leading-tight">
            {location ? (location.label ?? t("pinnedLocation")) : t("defaultLocation")}
          </span>
        </span>
      </button>
      <AddressPicker
        open={open}
        onClose={() => {
          setOpen(false);
        }}
      />
    </>
  );
}

type GeoState = "idle" | "locating" | "denied" | "unavailable";

export function AddressPicker({ open, onClose }: { open: boolean; onClose: () => void }) {
  const t = useTranslations("location");
  return (
    <Dialog size="md" closeOnBackdrop open={open} onClose={onClose} title={t("title")}>
      {/* Mounted only while open: it starts from the current location each time. */}
      <PickerBody onClose={onClose} />
    </Dialog>
  );
}

function PickerBody({ onClose }: { onClose: () => void }) {
  const t = useTranslations("location");
  const tPlaces = useTranslations("places");
  const router = useRouter();
  const session = useSession();
  const current = useDeliveryLocation();
  const [point, setPoint] = useState<DeliveryLocation>(() => readLocationCookie() ?? DEFAULT_LOCATION);
  const [label, setLabel] = useState(() => readLocationCookie()?.label ?? "");
  const [geo, setGeo] = useState<GeoState>("idle");
  const labelId = useId();
  const pinName = usePinName(browserApi, point);
  const inZone = useInZone(browserApi, point);

  const addresses = useQuery({
    queryKey: ["addresses"],
    queryFn: () => unwrap(browserApi.GET("/api/v1/me/addresses")),
    enabled: Boolean(session.data),
  });

  function locate() {
    if (!("geolocation" in navigator)) {
      setGeo("unavailable");
      return;
    }
    setGeo("locating");
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setPoint({ lat: position.coords.latitude, lng: position.coords.longitude });
        setGeo("idle");
      },
      (error) => {
        setGeo(error.code === error.PERMISSION_DENIED ? "denied" : "unavailable");
      },
      { enableHighAccuracy: true, timeout: 10_000, maximumAge: 60_000 },
    );
  }

  function save(location: DeliveryLocation) {
    setDeliveryLocation(location);
    onClose();
    router.refresh(); // the home page is rendered for the new location
  }

  return (
    <>
      <PlaceSearch
        api={browserApi}
        near={point}
        userId={session.data?.user_id ?? null}
        onSelect={(place) => {
          setPoint({ lat: place.lat, lng: place.lng });
          setLabel(place.name.slice(0, LABEL_MAX));
        }}
      />

      {addresses.data && addresses.data.items.length > 0 ? (
        <section className="flex flex-col gap-2">
          <h3 className="text-label">{t("savedAddresses")}</h3>
          <ul className="flex flex-col gap-2">
            {addresses.data.items.map((address) => (
              <li key={address.id}>
                <button
                  type="button"
                  aria-pressed={current?.lat === address.latitude && current.lng === address.longitude}
                  className={cn(
                    choiceVariants({ selected: current?.lat === address.latitude && current.lng === address.longitude }),
                    "w-full text-left",
                  )}
                  onClick={() => {
                    save({ lat: address.latitude, lng: address.longitude, label: address.address_text });
                  }}
                >
                  {address.address_text}
                </button>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <Button type="button" variant="secondary" onClick={locate} disabled={geo === "locating"}>
        <Crosshair aria-hidden />
        {geo === "locating" ? t("locating") : t("useMyLocation")}
      </Button>
      {geo === "denied" || geo === "unavailable" ? (
        <FieldError>
          {geo === "denied" ? t("geoDenied") : t("geoUnavailable")}
        </FieldError>
      ) : null}

      <p className="text-body-sm text-text-secondary">{t("pinHint")}</p>
      <MapView
        label={t("mapLabel")}
        center={point}
        markers={[{ id: "pin", kind: "pin", lat: point.lat, lng: point.lng, label: pinName ?? t("pinnedLocation") }]}
        onPick={setPoint}
      />
      <p aria-live="polite" className="text-body-sm">
        {pinName ?? t("pinnedLocation")}
      </p>
      {inZone === false ? <FieldError>{tPlaces("outsidePin")}</FieldError> : null}

      <Field id={labelId} label={t("labelField")}>
        <Input
          id={labelId}
          maxLength={LABEL_MAX}
          placeholder={t("labelPlaceholder")}
          value={label}
          onChange={(event) => {
            setLabel(event.target.value);
          }}
        />
      </Field>

      <Button
        type="button"
        disabled={inZone === false}
        onClick={() => {
          const name = label.trim() || pinName;
          save({ lat: point.lat, lng: point.lng, ...(name ? { label: name.slice(0, LABEL_MAX) } : {}) });
        }}
      >
        {t("save")}
      </Button>
    </>
  );
}
