"use client";

import { useFormatter } from "next-intl";
import { useCallback } from "react";

export const TIME_ZONE = "Africa/Addis_Ababa";

/** Money and dates in the user's language, Adama time (next-intl's timeZone). */
export function useFormat() {
  const format = useFormatter();
  const money = useCallback(
    (santim: number) =>
      format.number(santim / 100, { style: "currency", currency: "ETB", minimumFractionDigits: 2 }),
    [format],
  );
  const dateTime = useCallback(
    (iso: string | null | undefined) =>
      iso ? format.dateTime(new Date(iso), { dateStyle: "medium", timeStyle: "short" }) : "—",
    [format],
  );
  const time = useCallback((iso: string) => format.dateTime(new Date(iso), { timeStyle: "short" }), [format]);
  /** A YYYY-MM-DD local day from the API. */
  const day = useCallback(
    (value: string) => format.dateTime(new Date(`${value}T12:00:00+03:00`), { dateStyle: "medium" }),
    [format],
  );
  const month = useCallback(
    (value: string) => format.dateTime(new Date(`${value}-15T12:00:00+03:00`), { year: "numeric", month: "long" }),
    [format],
  );
  const count = useCallback((value: number) => format.number(value), [format]);
  return { money, dateTime, time, day, month, count };
}

/** Today in Adama as YYYY-MM-DD. */
export function adamaToday(now: Date = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: TIME_ZONE }).format(now);
}

/** `day` (YYYY-MM-DD) plus `days` days. */
export function addDays(day: string, days: number): string {
  const date = new Date(`${day}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}
