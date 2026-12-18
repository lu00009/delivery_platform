import type * as React from "react";

import { cn } from "../lib/cn";

export function Input({ className, type = "text", ...props }: React.ComponentProps<"input">) {
  return (
    <input
      type={type}
      className={cn(
        "flex min-h-12 w-full rounded-input border border-border bg-surface px-3 text-body text-text",
        "placeholder:text-text-secondary disabled:cursor-not-allowed disabled:opacity-40",
        "aria-[invalid=true]:border-error",
        className,
      )}
      {...props}
    />
  );
}
