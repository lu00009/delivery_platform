"use client";

import type { ReactElement } from "react";

import { Button, type ButtonProps } from "./button";
import { Tooltip } from "./tooltip";

interface IconButtonProps extends Omit<ButtonProps, "aria-label" | "size" | "children"> {
  /** What the button does: its accessible name and its tooltip. */
  label: string;
  /** A Lucide icon, or with `asChild` the element that holds it (e.g. a Link). */
  children: ReactElement;
  size?: "default" | "sm";
}

/** A square button with only an icon; the label shows as a tooltip. */
export function IconButton({ label, size = "default", variant = "ghost", type = "button", ...props }: IconButtonProps) {
  return (
    <Tooltip label={label}>
      <Button
        aria-label={label}
        variant={variant}
        size={size === "sm" ? "icon-sm" : "icon"}
        {...(props.asChild ? {} : { type })}
        {...props}
      />
    </Tooltip>
  );
}
