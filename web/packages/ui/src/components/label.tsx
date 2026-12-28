"use client";

import * as LabelPrimitive from "@radix-ui/react-label";
import type * as React from "react";

import { cn } from "../lib/cn";

interface LabelProps extends React.ComponentProps<typeof LabelPrimitive.Root> {
  /** Adds a red asterisk; put `aria-required` on the control itself. */
  required?: boolean;
}

export function Label({ className, required = false, ...props }: LabelProps) {
  return (
    <LabelPrimitive.Root
      className={cn(
        "text-body-sm font-medium text-text",
        // Generated content with an empty text alternative: seen, not read out.
        required && "after:ml-0.5 after:text-error after:content-['*'/'']",
        className,
      )}
      {...props}
    />
  );
}
