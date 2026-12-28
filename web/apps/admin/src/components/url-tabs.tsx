"use client";

import { Tab, TabList } from "@adamago/ui/components/tabs";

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
    <TabList aria-label={label}>
      {tabs.map((value) => (
        <Tab
          key={value}
          selected={current === value}
          onClick={() => {
            if (value === current) return;
            const patch: Record<string, null | string> = Object.fromEntries(resetParams.map((name) => [name, null]));
            set({ ...patch, tab: value === tabs[0] ? null : value });
          }}
        >
          {tabLabel(value)}
        </Tab>
      ))}
    </TabList>
  );
}
