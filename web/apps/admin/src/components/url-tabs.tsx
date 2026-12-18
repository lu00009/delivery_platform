"use client";

import { cn } from "@adamago/ui/lib/cn";

import { oneOf, useUrlState } from "@/lib/url-state";

/**
 * Tabs kept in the URL param `tab` (the first tab is the default and leaves
 * no param). Switching clears `resetParams`, the filters of the other tabs.
 */
export function useUrlTab<T extends string>(tabs: readonly [T, ...T[]]): T {
  const { get } = useUrlState();
  return oneOf(get("tab"), tabs) ?? tabs[0];
}

export function UrlTabs<T extends string>({
  tabs,
  label,
  tabLabel,
  resetParams = [],
}: {
  tabs: readonly [T, ...T[]];
  label: string;
  tabLabel: (tab: T) => string;
  resetParams?: readonly string[];
}) {
  const { set } = useUrlState();
  const current = useUrlTab(tabs);
  return (
    <div role="tablist" aria-label={label} className="flex gap-1 overflow-x-auto border-b border-border">
      {tabs.map((value) => (
        <button
          key={value}
          type="button"
          role="tab"
          aria-selected={current === value}
          className={cn(
            "-mb-px whitespace-nowrap border-b-2 px-4 py-2 text-body-sm",
            current === value ? "border-brand-pressed font-semibold" : "border-transparent text-text-secondary",
          )}
          onClick={() => {
            if (value === current) return;
            const patch: Record<string, null | string> = Object.fromEntries(resetParams.map((name) => [name, null]));
            set({ ...patch, tab: value === tabs[0] ? null : value });
          }}
        >
          {tabLabel(value)}
        </button>
      ))}
    </div>
  );
}
