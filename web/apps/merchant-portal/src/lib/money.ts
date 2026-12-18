// Money is integer santim (1 ETB = 100 santim) everywhere; never a float.

const ETB_PATTERN = /^(\d{1,7})(?:[.,](\d{1,2}))?$/;

/** "250", "250.5", "250.50" or "250,50" ETB -> santim; null for anything else (or above 9,999,999.99). */
export function parseEtb(input: string): number | null {
  const match = ETB_PATTERN.exec(input.trim());
  if (!match) return null;
  const birr = Number.parseInt(match[1] ?? "0", 10);
  const cents = Number.parseInt((match[2] ?? "").padEnd(2, "0") || "0", 10);
  return birr * 100 + cents;
}

/** Santim as the text of a price field, e.g. 25050 -> "250.50". */
export function santimToInput(santim: number): string {
  const sign = santim < 0 ? "-" : "";
  const abs = Math.abs(santim);
  return `${sign}${Math.floor(abs / 100)}.${String(abs % 100).padStart(2, "0")}`;
}
