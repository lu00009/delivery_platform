import { Card, CardDescription, CardTitle } from "@adamago/ui/components/card";
import type { ReactNode } from "react";

/** A block of a page with a heading. Keep what is inside flat: no cards within. */
export function Section({ title, description, children }: { title: string; description?: string; children: ReactNode }) {
  return (
    <section>
      <Card className="flex flex-col gap-4 p-4 sm:p-5">
        <div className="flex flex-col gap-1">
          <CardTitle>{title}</CardTitle>
          {description ? <CardDescription>{description}</CardDescription> : null}
        </div>
        {children}
      </Card>
    </section>
  );
}
