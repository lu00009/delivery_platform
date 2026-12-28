"use client";

// The anonymous cart, kept in this browser until the customer signs in; then
// CartMerge moves it into the server cart. It holds product choices only:
// never a token, never anything secret (the lint rule below guards tokens).

export interface LocalCartLine {
  /** Also the Idempotency-Key of the merge, so a retried merge cannot add a line twice. */
  key: string;
  productId: string;
  merchantId: string;
  merchantSlug: string | null;
  merchantName: string;
  name: string;
  imageUrl: string | null;
  /** Missing on lines saved before icons were kept. */
  iconKey?: string;
  /** Product price plus the chosen options, in santim, when it was added. */
  unitPriceSantim: number;
  quantity: number;
  optionIds: string[];
  optionNames: string[];
  note: string | null;
}

const STORAGE_KEY = "ag_cust_cart_v1";
const CHANGE_EVENT = "ag-cart-change";
const MAX_QUANTITY = 50;
const EMPTY: readonly LocalCartLine[] = [];

let cached: { raw: string | null; lines: readonly LocalCartLine[] } = { raw: null, lines: EMPTY };

function storage(): Storage | null {
  try {
    // eslint-disable-next-line no-restricted-globals -- the anonymous cart, not a token (see top)
    return typeof window === "undefined" ? null : localStorage;
  } catch {
    return null; // storage disabled: the cart lives for this page only
  }
}

function isLine(value: unknown): value is LocalCartLine {
  if (typeof value !== "object" || value === null) return false;
  const line = value as Record<string, unknown>;
  return (
    typeof line.key === "string" &&
    typeof line.productId === "string" &&
    typeof line.merchantId === "string" &&
    typeof line.name === "string" &&
    Number.isInteger(line.unitPriceSantim) &&
    Number.isInteger(line.quantity) &&
    Array.isArray(line.optionIds)
  );
}

/** Snapshot for useSyncExternalStore: the same array until the stored value changes. */
export function readLocalCart(): readonly LocalCartLine[] {
  const raw = storage()?.getItem(STORAGE_KEY) ?? null;
  if (raw === cached.raw) return cached.lines;
  let lines: readonly LocalCartLine[] = EMPTY;
  try {
    const parsed: unknown = raw ? JSON.parse(raw) : [];
    lines = Array.isArray(parsed) ? parsed.filter(isLine) : EMPTY;
  } catch {
    lines = EMPTY;
  }
  cached = { raw, lines };
  return lines;
}

export function serverSnapshot(): readonly LocalCartLine[] {
  return EMPTY;
}

function write(lines: readonly LocalCartLine[]): void {
  const store = storage();
  if (lines.length === 0) store?.removeItem(STORAGE_KEY);
  else store?.setItem(STORAGE_KEY, JSON.stringify(lines));
  window.dispatchEvent(new Event(CHANGE_EVENT));
}

export function subscribeLocalCart(onChange: () => void): () => void {
  const onStorage = (event: StorageEvent) => {
    if (event.key === STORAGE_KEY) onChange();
  };
  window.addEventListener(CHANGE_EVENT, onChange);
  window.addEventListener("storage", onStorage); // other tabs
  return () => {
    window.removeEventListener(CHANGE_EVENT, onChange);
    window.removeEventListener("storage", onStorage);
  };
}

function sameChoice(a: LocalCartLine, b: Omit<LocalCartLine, "key">): boolean {
  return (
    a.productId === b.productId &&
    a.note === b.note &&
    [...a.optionIds].sort().join() === [...b.optionIds].sort().join()
  );
}

/** Adds a line, or more of the same product with the same options and note. */
export function addLocalLine(line: Omit<LocalCartLine, "key">): void {
  const lines = readLocalCart();
  const existing = lines.find((l) => sameChoice(l, line));
  if (existing) {
    write(
      lines.map((l) =>
        l === existing ? { ...l, quantity: Math.min(MAX_QUANTITY, l.quantity + line.quantity) } : l,
      ),
    );
  } else {
    write([...lines, { ...line, key: crypto.randomUUID() }]);
  }
}

export function setLocalQuantity(key: string, quantity: number): void {
  const clamped = Math.max(1, Math.min(MAX_QUANTITY, quantity));
  write(readLocalCart().map((l) => (l.key === key ? { ...l, quantity: clamped } : l)));
}

export function removeLocalLine(key: string): void {
  write(readLocalCart().filter((l) => l.key !== key));
}
