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

const ETB_TEXT = /^(\d{1,9})(?:\.(\d{1,2}))?$/;

/**
 * ETB typed by an admin ("12", "12.5", "12.50") as integer santim, without
 * floating point; null when it is not a plain amount with at most 2 decimals.
 */
export function parseEtb(text: string): number | null {
  const match = ETB_TEXT.exec(text.trim().replace(/,/g, ""));
  if (!match) return null;
  const [, birr = "0", cents = ""] = match;
  return Number(birr) * 100 + Number(cents.padEnd(2, "0"));
}

/** Santim as an editable ETB amount ("1250" -> "12.50"). */
export function santimToEtbText(santim: number): string {
  const sign = santim < 0 ? "-" : "";
  const abs = Math.abs(santim);
  return `${sign}${Math.trunc(abs / 100)}.${String(abs % 100).padStart(2, "0")}`;
}

/** Basis points as a percentage (1500 -> "15%", 1250 -> "12.5%"). */
export function formatBps(bps: number): string {
  return `${(bps / 100).toLocaleString("en-ET", { maximumFractionDigits: 2 })}%`;
}

/** A distance in metres, as m below 1 km and km above. */
export function formatDistance(metres: number): string {
  return metres < 1000 ? `${metres} m` : `${(metres / 1000).toFixed(1)} km`;
}

/** Today's date in Adama (YYYY-MM-DD). */
export function todayLocal(): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: TIME_ZONE }).format(new Date());
}

/** A YYYY-MM-DD date moved by `days`. */
export function addDays(date: string, days: number): string {
  const value = new Date(`${date}T00:00:00Z`);
  value.setUTCDate(value.getUTCDate() + days);
  return value.toISOString().slice(0, 10);
}

/** Adama has no daylight saving: always UTC+3. */
const ADDIS_OFFSET = "+03:00";
const ADDIS_OFFSET_MS = 3 * 60 * 60 * 1000;

/** An API timestamp as a <input type="datetime-local"> value in Adama time ("2026-12-17T09:30"). */
export function toLocalInput(iso: string | null | undefined): string {
  if (!iso) return "";
  return new Date(new Date(iso).getTime() + ADDIS_OFFSET_MS).toISOString().slice(0, 16);
}

/** A datetime-local value (Adama time) as an ISO timestamp with its offset; null when empty. */
export function fromLocalInput(value: string): string | null {
  return value ? `${value}:00${ADDIS_OFFSET}` : null;
}
