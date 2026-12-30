/** Limits of the API (`LandmarkCreateIn`). */
export const NAME_MAX = 120;
export const ALIASES_MAX = 20;

/** One other name per line; blank lines are dropped. */
export function parseAliases(text: string): string[] {
  return text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
}
