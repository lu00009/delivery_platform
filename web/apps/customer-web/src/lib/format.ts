// Money is integer santim everywhere (AGENTS.md section 3); it becomes ETB only here, for display.

/**
 * "ETB 250.00" in the page's locale. Afaan Oromo uses the English form: browsers have no
 * data for it but Node.js does, so the price would change ("Br", then "ETB") as the page loads.
 */
export function formatEtb(santim: number, locale: string): string {
  return new Intl.NumberFormat(locale === "am" ? locale : "en-ET", {
    style: "currency",
    currency: "ETB",
    minimumFractionDigits: 2,
  }).format(santim / 100);
}

/** "350 m" / "1.2 km". */
export function formatDistance(metres: number, locale: string): string {
  if (metres < 1000) {
    return new Intl.NumberFormat(locale, { style: "unit", unit: "meter", maximumFractionDigits: 0 }).format(
      Math.round(metres / 10) * 10,
    );
  }
  return new Intl.NumberFormat(locale, {
    style: "unit",
    unit: "kilometer",
    maximumFractionDigits: 1,
  }).format(metres / 1000);
}
