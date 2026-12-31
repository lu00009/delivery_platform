/** The first letters of the first two words: "Dev Customer" -> "DC". Works for Ethiopic too. */
export function initials(name: string): string {
  return name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((word) => Array.from(word)[0]?.toUpperCase() ?? "")
    .join("");
}

/** The circle with a person's initials before their name, so rows are easier to tell apart. */
export function Initials({ name }: { name: string }) {
  return (
    <span
      aria-hidden
      className="inline-flex size-8 shrink-0 items-center justify-center rounded-chip bg-surface-2 text-caption text-text"
    >
      {initials(name)}
    </span>
  );
}
