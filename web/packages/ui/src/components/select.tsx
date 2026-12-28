import { ChevronDown } from "lucide-react";
import type * as React from "react";

import { cn } from "../lib/cn";
import { controlClass } from "./input";

interface SelectProps extends React.ComponentProps<"select"> {
  /** Classes of the wrapper, e.g. its width. */
  wrapperClassName?: string;
}

/** The native select (its menu, keyboard and mobile picker) in the look of the inputs. */
export function Select({ className, wrapperClassName, ...props }: SelectProps) {
  return (
    <span className={cn("relative block", wrapperClassName)}>
      <select
        className={cn(controlClass, "min-h-control cursor-pointer appearance-none truncate pr-8", className)}
        {...props}
      />
      <ChevronDown
        aria-hidden
        className="pointer-events-none absolute right-2 top-1/2 size-4 -translate-y-1/2 text-text-secondary"
      />
    </span>
  );
}
