import type * as React from "react";

import { cn } from "../lib/cn";

/** A group of related content: surface with a thin border, no shadow (design/README.md). */
export function Card({ className, ...props }: React.ComponentProps<"div">) {
  return <div className={cn("rounded-card border border-border bg-surface text-text", className)} {...props} />;
}

export function CardHeader({ className, ...props }: React.ComponentProps<"div">) {
  return <div className={cn("flex flex-col gap-1 px-4 pt-4 sm:px-5", className)} {...props} />;
}

export function CardTitle({ className, ...props }: React.ComponentProps<"h2">) {
  return <h2 className={cn("font-display text-title", className)} {...props} />;
}

export function CardDescription({ className, ...props }: React.ComponentProps<"p">) {
  return <p className={cn("text-body-sm text-text-secondary", className)} {...props} />;
}

export function CardContent({ className, ...props }: React.ComponentProps<"div">) {
  return <div className={cn("px-4 py-4 sm:px-5", className)} {...props} />;
}

/** A figure with its label; the grid around it decides the columns. */
export function Stat({
  label,
  value,
  hint,
  className,
}: {
  label: React.ReactNode;
  value: React.ReactNode;
  hint?: React.ReactNode;
  className?: string;
}) {
  return (
    <Card className={cn("flex h-full flex-col gap-1 px-4 py-3", className)}>
      <span className="text-caption text-text-secondary">{label}</span>
      <span className="font-display text-h2 tabular-nums">{value}</span>
      {hint ? <span className="text-caption font-normal text-text-secondary">{hint}</span> : null}
    </Card>
  );
}
