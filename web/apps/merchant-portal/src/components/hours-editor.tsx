"use client";

import { FieldError } from "@adamago/ui/components/field";
import type { Schemas } from "@adamago/api-client";
import { Input } from "@adamago/ui/components/input";
import { useTranslations } from "next-intl";

import { Switch } from "./switch";

export type HoursIn = Schemas["HoursIn"];

export interface DayHours {
  open: boolean;
  opensAt: string;
  closesAt: string;
}

export const WEEKDAYS = [0, 1, 2, 3, 4, 5, 6] as const;
const WEEKDAY_KEYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"] as const;

/** The API's week (missing days are closed) as editable rows, Monday first. */
export function toDayHours(hours: Schemas["HoursOut"][]): DayHours[] {
  return WEEKDAYS.map((weekday) => {
    const day = hours.find((h) => h.weekday === weekday);
    return day && !day.closed && day.opens_at && day.closes_at
      ? { open: true, opensAt: day.opens_at.slice(0, 5), closesAt: day.closes_at.slice(0, 5) }
      : { open: false, opensAt: "08:00", closesAt: "22:00" };
  });
}

/** The rows as the API's `hours`, or the index of the first day with invalid times. */
export function toHoursIn(days: DayHours[]): { hours: HoursIn[] } | { invalidDay: number } {
  const hours: HoursIn[] = [];
  for (const [weekday, day] of days.entries()) {
    if (!day.open) {
      hours.push({ weekday, closed: true });
      continue;
    }
    if (!day.opensAt || !day.closesAt || day.opensAt === day.closesAt) return { invalidDay: weekday };
    hours.push({ weekday, closed: false, opens_at: day.opensAt, closes_at: day.closesAt });
  }
  return { hours };
}

/** One row per weekday: open switch, opening and closing time (closing earlier = after midnight). */
export function HoursEditor({
  value,
  onChange,
  invalidDay,
}: {
  value: DayHours[];
  onChange: (value: DayHours[]) => void;
  invalidDay?: number | null;
}) {
  const t = useTranslations("hours");
  const set = (index: number, patch: Partial<DayHours>) => {
    onChange(value.map((day, i) => (i === index ? { ...day, ...patch } : day)));
  };
  return (
    <fieldset className="flex flex-col divide-y divide-border border-y border-border">
      <legend className="sr-only">{t("legend")}</legend>
      {value.map((day, index) => {
        const name = t(WEEKDAY_KEYS[index] ?? "monday");
        const invalid = invalidDay === index;
        return (
          <div key={name} className="flex flex-wrap items-center min-h-14 gap-x-4 gap-y-2 py-2">
            <span className="w-28 text-body-sm font-medium">{name}</span>
            <Switch
              checked={day.open}
              label={t("openOn", { day: name })}
              onChange={(open) => {
                set(index, { open });
              }}
            />
            {day.open ? (
              <span className="flex flex-wrap items-center gap-2">
                <Input
                  type="time"
                  aria-label={t("opensAt", { day: name })}
                  className="w-32"
                  value={day.opensAt}
                  aria-invalid={invalid || undefined}
                  onChange={(event) => {
                    set(index, { opensAt: event.target.value });
                  }}
                />
                <span aria-hidden>–</span>
                <Input
                  type="time"
                  aria-label={t("closesAt", { day: name })}
                  className="w-32"
                  value={day.closesAt}
                  aria-invalid={invalid || undefined}
                  onChange={(event) => {
                    set(index, { closesAt: event.target.value });
                  }}
                />
                {day.closesAt < day.opensAt ? (
                  <span className="text-caption text-text-secondary">{t("overnight")}</span>
                ) : null}
              </span>
            ) : (
              <span className="text-body-sm text-text-secondary">{t("closed")}</span>
            )}
            {invalid ? (
              <FieldError className="w-full">
                {t("invalid")}
              </FieldError>
            ) : null}
          </div>
        );
      })}
    </fieldset>
  );
}
