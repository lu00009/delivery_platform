import type { ReactNode } from "react";

import { Card } from "../components/card";

/** The sign-in pages: one narrow card on the canvas, the language and theme switches under it. */
export function AuthPage({
  brand,
  title,
  subtitle,
  footer,
  children,
}: {
  brand?: string;
  title: string;
  subtitle?: string;
  footer?: ReactNode;
  children: ReactNode;
}) {
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center gap-6 px-4 py-10">
      {brand ? <p className="font-display text-title">{brand}</p> : null}
      <Card className="flex w-full max-w-sm flex-col gap-5 p-6">
        <div className="flex flex-col gap-1">
          <h1 className="font-display text-h1">{title}</h1>
          {subtitle ? <p className="text-body-sm text-text-secondary">{subtitle}</p> : null}
        </div>
        {children}
      </Card>
      {footer ? <div className="flex items-center gap-2">{footer}</div> : null}
    </main>
  );
}
