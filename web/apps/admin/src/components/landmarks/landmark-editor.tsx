"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Card, CardContent } from "@adamago/ui/components/card";
import { Field, FieldError } from "@adamago/ui/components/field";
import { Input } from "@adamago/ui/components/input";
import { PageHeader } from "@adamago/ui/components/page-header";
import { Select } from "@adamago/ui/components/select";
import { Textarea } from "@adamago/ui/components/textarea";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { type SubmitEvent, useEffect, useRef, useState } from "react";

import { useLeaflet } from "@/components/map/use-leaflet";
import { DetailSkeleton, QueryError } from "@/components/query-state";
import { api } from "@/lib/api";

import { LANDMARK_CATEGORIES, type LandmarkCategory } from "./categories";
import { ALIASES_MAX, NAME_MAX, parseAliases } from "./aliases";

type Landmark = Schemas["LandmarkOut"];

interface Point {
  latitude: number;
  longitude: number;
}

/** Add (`id` = "new") or edit a landmark: names in three languages, other names, and its point. */
export function LandmarkEditor({ id, tileHost }: { id: string; tileHost: string | null }) {
  const isNew = id === "new";
  const query = useQuery({
    queryKey: ["admin", "landmarks", "detail", id],
    queryFn: () =>
      unwrap(api.GET("/api/v1/admin/landmarks/{landmark_id}", { params: { path: { landmark_id: id } } })),
    enabled: !isNew,
  });
  if (!isNew && query.isPending) return <DetailSkeleton />;
  if (!isNew && query.isError) return <QueryError error={query.error} onRetry={() => void query.refetch()} />;
  return <LandmarkForm key={query.data?.updated_at ?? "new"} landmark={query.data ?? null} tileHost={tileHost} />;
}

function LandmarkForm({ landmark, tileHost }: { landmark: Landmark | null; tileHost: string | null }) {
  const t = useTranslations("landmarks");
  const router = useRouter();
  const client = useQueryClient();
  const [names, setNames] = useState({
    en: landmark?.name_en ?? "",
    am: landmark?.name_am ?? "",
    om: landmark?.name_om ?? "",
  });
  const [aliases, setAliases] = useState(landmark?.aliases.join("\n") ?? "");
  const [category, setCategory] = useState<LandmarkCategory>(landmark?.category ?? "other");
  const [active, setActive] = useState(landmark?.is_active ?? true);
  const [toVerify, setToVerify] = useState(landmark?.needs_verification ?? false);
  const [point, setPoint] = useState<Point | null>(landmark);
  const [errors, setErrors] = useState<{ name: string | null; aliases: string | null; point: string | null }>({
    name: null,
    aliases: null,
    point: null,
  });

  const save = useMutation({
    mutationFn: (at: Point) => {
      const body = {
        name_en: names.en.trim(),
        name_am: names.am.trim() || null,
        name_om: names.om.trim() || null,
        aliases: parseAliases(aliases),
        category,
        latitude: at.latitude,
        longitude: at.longitude,
        is_active: active,
        needs_verification: toVerify,
      };
      return landmark
        ? unwrap(
            api.PATCH("/api/v1/admin/landmarks/{landmark_id}", {
              params: { path: { landmark_id: landmark.id } },
              body,
            }),
          )
        : unwrap(api.POST("/api/v1/admin/landmarks", { body }));
    },
    onSuccess: async (saved) => {
      toast.success(t("saved"));
      await client.invalidateQueries({ queryKey: ["admin", "landmarks"] });
      if (!landmark) router.replace(`/landmarks/${saved.id}`);
    },
  });

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const list = parseAliases(aliases);
    const next = {
      name: names.en.trim() ? null : t("nameRequired"),
      aliases:
        list.length > ALIASES_MAX || list.some((alias) => alias.length > NAME_MAX)
          ? t("aliasesInvalid", { count: ALIASES_MAX, length: NAME_MAX })
          : null,
      point: point ? null : t("pointRequired"),
    };
    setErrors(next);
    if (!point || next.name || next.aliases) return;
    save.mutate(point);
  }

  const nameField = (language: "en" | "am" | "om", label: string, error: string | null, hint?: string) => (
    <Field label={label} error={error} hint={hint}>
      {(props) => (
        <Input
          {...props}
          lang={language}
          maxLength={NAME_MAX}
          value={names[language]}
          onChange={(event) => {
            setNames({ ...names, [language]: event.target.value });
          }}
        />
      )}
    </Field>
  );

  return (
    <>
      <PageHeader
        breadcrumbs={[{ label: t("title"), href: "/landmarks" }]}
        title={landmark ? landmark.name_en : t("new")}
      />
      <form noValidate onSubmit={submit} className="flex flex-col gap-4">
        <Card>
          <CardContent className="grid gap-4 pt-6 sm:grid-cols-3">
            {nameField("en", t("nameEn"), errors.name)}
            {nameField("am", t("nameAm"), null, t("nameHint"))}
            {nameField("om", t("nameOm"), null, t("nameHint"))}
            <Field label={t("category")}>
              {(props) => (
                <Select
                  {...props}
                  value={category}
                  onChange={(event) => {
                    setCategory(event.target.value as LandmarkCategory);
                  }}
                >
                  {LANDMARK_CATEGORIES.map((value) => (
                    <option key={value} value={value}>
                      {t(`categories.${value}`)}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label={t("aliases")} hint={t("aliasesHint")} error={errors.aliases} className="sm:col-span-2">
              {(props) => (
                <Textarea
                  {...props}
                  rows={4}
                  value={aliases}
                  onChange={(event) => {
                    setAliases(event.target.value);
                  }}
                />
              )}
            </Field>
            <Check label={t("activeLabel")} checked={active} onChange={setActive} />
            <Check label={t("toVerifyLabel")} checked={toVerify} onChange={setToVerify} />
          </CardContent>
        </Card>
        <p className="text-body-sm text-text-secondary">{t("mapHelp")}</p>
        {tileHost ? (
          <PointMap tileHost={tileHost} point={point} onChange={setPoint} />
        ) : (
          <p className="rounded-card border border-border bg-surface p-6 text-body-sm">{t("noTiles")}</p>
        )}
        <p aria-live="polite" className="text-caption text-text-secondary">
          {point ? t("picked", { lat: point.latitude.toFixed(5), lng: point.longitude.toFixed(5) }) : t("notPicked")}
        </p>
        {errors.point && !point ? <FieldError>{errors.point}</FieldError> : null}
        <div className="flex justify-end">
          <Button type="submit" disabled={save.isPending}>
            {landmark ? t("save") : t("create")}
          </Button>
        </div>
      </form>
    </>
  );
}

function Check({ label, checked, onChange }: { label: string; checked: boolean; onChange: (value: boolean) => void }) {
  return (
    <label className="flex items-center gap-3 text-body-sm sm:col-span-3">
      <input
        type="checkbox"
        className="size-4 shrink-0 coarse:size-5"
        checked={checked}
        onChange={(event) => {
          onChange(event.target.checked);
        }}
      />
      {label}
    </label>
  );
}

/** Click the map to put the landmark there; drag its marker to correct it. */
function PointMap({
  tileHost,
  point,
  onChange,
}: {
  tileHost: string;
  point: Point | null;
  onChange: (point: Point) => void;
}) {
  const t = useTranslations("landmarks");
  const tMap = useTranslations("map");
  const container = useRef<HTMLDivElement>(null);
  const handle = useLeaflet(container, tileHost, tMap("attribution"));
  const centred = useRef(false);

  useEffect(() => {
    if (!handle) return;
    const put = (event: { latlng: { lat: number; lng: number } }) => {
      onChange({ latitude: event.latlng.lat, longitude: event.latlng.lng });
    };
    handle.map.on("click", put);
    return () => {
      handle.map.off("click", put);
    };
  }, [handle, onChange]);

  useEffect(() => {
    if (!handle || !point) return;
    const { L, map } = handle;
    const marker = L.marker([point.latitude, point.longitude], {
      draggable: true,
      keyboard: true,
      title: t("markerTitle"),
      icon: L.divIcon({
        className: "",
        html: '<span style="display:block;width:18px;height:18px;border-radius:9999px;background:#1d4ed8;border:3px solid #fff;box-shadow:0 0 0 1px #1d4ed8"></span>',
        iconSize: [18, 18],
        iconAnchor: [9, 9],
      }),
    });
    marker.on("dragend", () => {
      const { lat, lng } = marker.getLatLng();
      onChange({ latitude: lat, longitude: lng });
    });
    marker.addTo(map);
    if (!centred.current) {
      centred.current = true;
      map.setView([point.latitude, point.longitude], 16);
    }
    return () => {
      marker.remove();
    };
  }, [handle, point, onChange, t]);

  return (
    <div
      ref={container}
      role="application"
      aria-label={t("mapLabel")}
      className="z-0 h-[32rem] w-full cursor-crosshair overflow-hidden rounded-card border border-border bg-surface-2"
    />
  );
}
