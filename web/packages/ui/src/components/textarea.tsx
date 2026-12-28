import type * as React from "react";

import { cn } from "../lib/cn";
import { controlClass } from "./input";

export function Textarea({ className, rows = 3, ...props }: React.ComponentProps<"textarea">) {
  return <textarea rows={rows} className={cn(controlClass, "block min-h-20 py-2", className)} {...props} />;
}
