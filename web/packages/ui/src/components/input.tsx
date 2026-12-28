import type * as React from "react";

import { cn } from "../lib/cn";

/** Shared look of every text control: Input, Select and Textarea. */
export const controlClass = cn(
  "w-full rounded-input border border-border-strong bg-surface px-3 text-body-sm text-text transition-colors coarse:text-body",
  "placeholder:text-text-secondary hover:border-text-secondary disabled:cursor-not-allowed disabled:opacity-40",
  "focus-visible:border-action focus-visible:outline-offset-0",
  "aria-[invalid=true]:border-error aria-[invalid=true]:focus-visible:outline-error",
);

export function Input({ className, type = "text", ...props }: React.ComponentProps<"input">) {
  return <input type={type} className={cn(controlClass, "flex min-h-control", className)} {...props} />;
}
