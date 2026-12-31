import { Card, CardTitle as BaseCardTitle } from "@adamago/ui/components/card";
import { cn } from "@adamago/ui/lib/cn";
import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { IconTile, type TileTone } from "./icon-tile";

export { Card, CardContent, CardDescription, CardHeader } from "@adamago/ui/components/card";

/** A card's title, with an icon that says at a glance what the card is about. */
export function CardTitle({ icon, tone, children }: { icon?: LucideIcon; tone?: TileTone; children: ReactNode }) {
  if (!icon) return <BaseCardTitle>{children}</BaseCardTitle>;
  return (
    <div className="flex items-center gap-2.5">
      <IconTile icon={icon} tone={tone} size="sm" />
      <BaseCardTitle>{children}</BaseCardTitle>
    </div>
  );
}

/** A figure with its label and icon; the grid around it decides the columns. */
export function Stat({
  label,
  value,
  hint,
  icon,
  tone,
  className,
}: {
  label: string;
  value: string;
  hint?: string;
  icon: LucideIcon;
  tone?: TileTone;
  className?: string;
}) {
  return (
    <Card className={cn("flex h-full items-center gap-3 p-4", className)}>
      <IconTile icon={icon} tone={tone} size="lg" />
      <span className="flex min-w-0 flex-col">
        <span className="text-caption text-text-secondary">{label}</span>
        <span className="font-display text-h1 tabular-nums">{value}</span>
        {hint ? <span className="text-caption font-normal text-text-secondary">{hint}</span> : null}
      </span>
    </Card>
  );
}
