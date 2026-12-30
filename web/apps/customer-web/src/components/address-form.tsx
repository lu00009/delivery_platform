"use client";

import { choiceVariants } from "@adamago/ui/components/choice";
import { Field, FieldError } from "@adamago/ui/components/field";
import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { PlaceSearch } from "@adamago/ui/components/place-search";
import { useInZone, usePinName } from "@adamago/ui/lib/use-places";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Crosshair } from "lucide-react";
import dynamic from "next/dynamic";
import { useTranslations } from "next-intl";
import { useId, useState } from "react";

import { browserApi } from "@/lib/browser-api";
import { DEFAULT_LOCATION } from "@/lib/location";
import { useSession } from "@/lib/session";

import { useDeliveryLocation } from "./address-picker";

const MapView = dynamic(() => import("./map-view").then((m) => m.MapView), { ssr: false });

const LABELS: Schemas["AddressLabel"][] = ["home", "work", "other"];

/** A new saved address: pin on the map (starts at the chosen location), text, landmark. */
export function AddressForm({ onSaved, onCancel }: { onSaved: (address: Schemas["AddressOut"]) => void; onCancel?: () => void }) {
  const t = useTranslations("address");
  const tLocation = useTranslations("location");
  const tPlaces = useTranslations("places");
  const client = useQueryClient();
  const session = useSession();
  const chosen = useDeliveryLocation();
  const [point, setPoint] = useState(chosen ?? DEFAULT_LOCATION);
  const [label, setLabel] = useState<Schemas["AddressLabel"]>("home");
  const [text, setText] = useState(chosen?.label ?? "");
  const [landmark, setLandmark] = useState("");
  const [instructions, setInstructions] = useState("");
  const [showErrors, setShowErrors] = useState(false);
  const pinName = usePinName(browserApi, point);
  const inZone = useInZone(browserApi, point);
  const ids = { text: useId(), landmark: useId(), instructions: useId() };

  const save = useMutation({
    mutationFn: () =>
      unwrap(
        browserApi.POST("/api/v1/me/addresses", {
          body: {
            label,
            latitude: point.lat,
            longitude: point.lng,
            address_text: text.trim(),
            landmark: landmark.trim() || null,
            instructions: instructions.trim() || null,
            is_default: true,
          },
        }),
      ),
    onSuccess: async (address) => {
      await client.invalidateQueries({ queryKey: ["addresses"] });
      onSaved(address);
    },
  });

  return (
    <form
      noValidate
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        if (!text.trim()) {
          setShowErrors(true);
          return;
        }
        save.mutate();
      }}
    >
      <div className="flex flex-wrap gap-2" role="radiogroup" aria-label={t("label")}>
        {LABELS.map((value) => (
          <button
            key={value}
            type="button"
            role="radio"
            aria-checked={label === value}
            onClick={() => {
              setLabel(value);
            }}
            className={choiceVariants({ shape: "chip", selected: label === value })}
          >
            {t(`labels.${value}`)}
          </button>
        ))}
      </div>
      <PlaceSearch
        api={browserApi}
        near={point}
        userId={session.data?.user_id ?? null}
        onSelect={(place) => {
          setPoint({ lat: place.lat, lng: place.lng });
          setText(place.name);
        }}
      />
      <Button
        type="button"
        variant="secondary"
        size="sm"
        className="self-start"
        onClick={() => {
          navigator.geolocation.getCurrentPosition(
            (p) => {
              setPoint({ lat: p.coords.latitude, lng: p.coords.longitude });
            },
            () => undefined,
            { enableHighAccuracy: true, timeout: 10_000 },
          );
        }}
      >
        <Crosshair aria-hidden />
        {tLocation("useMyLocation")}
      </Button>
      <MapView
        label={tLocation("mapLabel")}
        center={point}
        markers={[{ id: "pin", kind: "pin", lat: point.lat, lng: point.lng, label: pinName ?? tLocation("pinnedLocation") }]}
        onPick={setPoint}
      />
      <p aria-live="polite" className="text-body-sm">
        {pinName ?? tLocation("pinnedLocation")}
      </p>
      <p className="text-caption text-text-secondary">{tLocation("pinHint")}</p>
      {inZone === false ? <FieldError>{tPlaces("outsidePin")}</FieldError> : null}
      <Field id={ids.text} label={t("text")} error={showErrors && !text.trim() ? t("textRequired") : null}>
        <Input
          id={ids.text}
          maxLength={500}
          value={text}
          placeholder={t("textPlaceholder")}
          aria-invalid={showErrors && !text.trim() ? true : undefined}
          onChange={(event) => {
            setText(event.target.value);
          }}
        />
        </Field>
      <Field id={ids.landmark} label={t("landmark")}>
        <Input id={ids.landmark} maxLength={200} value={landmark} onChange={(event) => { setLandmark(event.target.value); }} />
      </Field>
      <Field id={ids.instructions} label={t("instructions")}>
        <Input id={ids.instructions} maxLength={500} value={instructions} onChange={(event) => { setInstructions(event.target.value); }} />
      </Field>
      <div className="flex gap-2">
        <Button type="submit" disabled={save.isPending || inZone === false} className="flex-1">
          {t("save")}
        </Button>
        {onCancel ? (
          <Button type="button" variant="secondary" onClick={onCancel}>
            {t("cancel")}
          </Button>
        ) : null}
      </div>
    </form>
  );
}
