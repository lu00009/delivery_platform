import { cn } from "@adamago/ui/lib/cn";
import type { ReactNode } from "react";

import { CONTAINER } from "./container";
import { SiteFooter, SiteHeader } from "./site-header";
import { OfflineBanner } from "./states";

/** The frame of every shop page: header, content and a footer that stays at the bottom of short pages. */
export function SitePage({
  children,
  search = true,
  bleed = false,
  className,
}: {
  children: ReactNode;
  /** Off where the page has its own search box. */
  search?: boolean;
  /** The page draws full-width bands itself and puts CONTAINER inside them. */
  bleed?: boolean;
  className?: string;
}) {
  return (
    <div className="flex min-h-dvh flex-col">
      <SiteHeader search={search} />
      <OfflineBanner />
      <main className={cn("flex-1", !bleed && [CONTAINER, "py-6 sm:py-8"], className)}>{children}</main>
      <SiteFooter />
    </div>
  );
}
