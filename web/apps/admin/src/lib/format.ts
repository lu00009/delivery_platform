const TIME_ZONE = "Africa/Addis_Ababa";

const money = new Intl.NumberFormat("en-ET", {
  style: "currency",
  currency: "ETB",
  minimumFractionDigits: 2,
});
const count = new Intl.NumberFormat("en-ET");
const dateTime = new Intl.DateTimeFormat("en-GB", {
  timeZone: TIME_ZONE,
  dateStyle: "medium",
  timeStyle: "short",
});
const dateOnly = new Intl.DateTimeFormat("en-GB", { timeZone: TIME_ZONE, dateStyle: "medium" });

/** Santim (integer) as ETB, e.g. 30500 -> "ETB 305.00". */
export function formatSantim(santim: number): string {
  return money.format(santim / 100);
}

export function formatCount(value: number): string {
  return count.format(value);
}

/** An API timestamp (UTC) in Adama time; "—" for null. */
export function formatDateTime(value: string | null | undefined): string {
  return value ? dateTime.format(new Date(value)) : "—";
}

/** A YYYY-MM-DD local date as written by the API. */
export function formatDate(value: string): string {
  return dateOnly.format(new Date(`${value}T12:00:00+03:00`));
}
