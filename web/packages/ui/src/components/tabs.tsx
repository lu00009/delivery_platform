import type * as React from "react";

import { cn } from "../lib/cn";

/** Underlined tabs above a list or a page section. */
export function TabList({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      role="tablist"
      className={cn("flex gap-1 overflow-x-auto overflow-y-hidden border-b border-border", className)}
      {...props}
    />
  );
}

export function Tab({ selected, className, ...props }: React.ComponentProps<"button"> & { selected: boolean }) {
  return (
    <button
      type="button"
      role="tab"
      aria-selected={selected}
      className={cn(
        "flex min-h-control items-center gap-2 whitespace-nowrap border-b-2 px-3 text-label transition-colors focus-visible:-outline-offset-2",
        selected ? "border-action text-text" : "border-transparent text-text-secondary hover:text-text",
        className,
      )}
      {...props}
    />
  );
}
