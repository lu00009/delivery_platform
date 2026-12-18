import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import type * as React from "react";

import { cn } from "../lib/cn";

// Variants follow design/README.md: one primary (action) button per screen,
// secondary = brand-pressed outline, destructive = error fill.
export const buttonVariants = cva(
  "inline-flex min-h-12 items-center justify-center gap-2 whitespace-nowrap rounded-button px-4 text-title transition-colors disabled:pointer-events-none disabled:opacity-40 [&_svg]:size-5 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        primary: "bg-action text-on-action shadow-none hover:bg-brand-pressed active:bg-brand-pressed",
        secondary:
          "border border-brand-pressed bg-surface text-brand-pressed hover:bg-brand-soft hover:text-text",
        ghost: "text-text hover:bg-surface-2",
        link: "min-h-0 px-0 text-brand-pressed underline-offset-4 hover:underline",
        destructive: "bg-error text-on-action hover:bg-error/90",
      },
      size: {
        default: "",
        sm: "min-h-10 rounded-input px-3 text-body-sm",
        icon: "size-12 px-0",
      },
    },
    defaultVariants: { variant: "primary", size: "default" },
  },
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  /** Render the child element (e.g. a Link) with the button's styles. */
  asChild?: boolean;
}

export function Button({ className, variant, size, asChild = false, ...props }: ButtonProps) {
  const Component = asChild ? Slot : "button";
  return <Component className={cn(buttonVariants({ variant, size }), className)} {...props} />;
}
