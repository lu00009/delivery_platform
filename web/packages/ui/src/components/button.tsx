import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import type * as React from "react";

import { cn } from "../lib/cn";

// Variants follow design/README.md: one primary (action) button per page,
// everything else neutral; red only for destructive and irreversible actions.
export const buttonVariants = cva(
  "inline-flex min-h-control shrink-0 items-center justify-center gap-2 whitespace-nowrap rounded-button px-3 text-label transition-colors disabled:pointer-events-none disabled:opacity-40 [&_svg]:size-4 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        primary: "bg-action text-on-action hover:bg-action-pressed active:bg-action-pressed",
        secondary: "border border-border-strong bg-surface text-text hover:bg-bg active:bg-surface-2",
        ghost: "text-text hover:bg-surface-2",
        link: "min-h-0 px-0 text-action underline-offset-4 hover:underline",
        /** Confirms something destructive, e.g. in a dialog. */
        destructive: "bg-error text-on-action hover:bg-error/90",
        /** Opens a destructive dialog: neutral outline, red label. */
        "destructive-outline": "border border-border-strong bg-surface text-error hover:border-error hover:bg-bg",
      },
      size: {
        default: "",
        sm: "min-h-control-sm px-2",
        /** The one main action of a customer page (checkout, add to cart, sign in). */
        lg: "min-h-control-lg px-4",
        icon: "size-control px-0",
        "icon-sm": "size-control-sm min-h-control-sm px-0",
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
