import Link from "next/link";
import type { ReactNode } from "react";

import { Card } from "../components/card";
import { cn } from "../lib/cn";

/**
 * The sign-in pages: one narrow card on the canvas, the language and theme
 * switches under it. With `aside`, a brand panel fills the left half on wide screens.
 */
export function AuthPage({
  brand,
  brandHref,
  title,
  subtitle,
  footer,
  aside,
  children,
}: {
  brand?: string;
  /** Where the brand name leads, when the site can be used signed out. */
  brandHref?: string;
  title: string;
  subtitle?: string;
  footer?: ReactNode;
  aside?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className={cn("min-h-dvh", aside && "lg:grid lg:grid-cols-2")}>
      {aside ? (
        <div className="hidden flex-col items-center justify-center gap-8 bg-primary-soft p-10 text-on-primary-soft lg:flex">
          {aside}
        </div>
      ) : null}
      <main className="flex min-h-dvh flex-col items-center justify-center gap-6 px-4 py-10">
        {brand ? (
          <p className="font-display text-h1">{brandHref ? <Link href={brandHref}>{brand}</Link> : brand}</p>
        ) : null}
        <Card className="flex w-full max-w-md flex-col gap-6 p-6 sm:p-8">
          <div className="flex flex-col gap-1">
            <h1 className="font-display text-h1">{title}</h1>
            {subtitle ? <p className="text-body-sm text-text-secondary">{subtitle}</p> : null}
          </div>
          {children}
        </Card>
        {footer ? <div className="flex items-center gap-2">{footer}</div> : null}
      </main>
    </div>
  );
}
