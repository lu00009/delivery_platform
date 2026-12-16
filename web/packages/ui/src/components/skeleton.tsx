import type * as React from "react";

import { cn } from "../lib/cn";

/** Loading placeholder: surface-2 block (design/README.md). */
export function Skeleton({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      aria-hidden="true"
      className={cn("animate-pulse rounded-input bg-surface-2 motion-reduce:animate-none", className)}
      {...props}
    />
  );
}
