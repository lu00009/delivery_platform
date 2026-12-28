"use client";

import { useSyncExternalStore } from "react";

const never = () => () => undefined;

/**
 * False on the server and during hydration, true after it. Session and cart data
 * can already be in the query cache when a part of the page hydrates later than
 * the rest: whatever depends on them must first render what the server rendered.
 */
export function useHydrated(): boolean {
  return useSyncExternalStore(never, () => true, () => false);
}
