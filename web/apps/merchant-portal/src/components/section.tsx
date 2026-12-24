import type { ReactNode } from "react";

/** A card-like block of a page, with a heading. */
export function Section({ title, description, children }: { title: string; description?: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-4 rounded-card border border-border bg-surface shadow-card p-6">
      <div className="flex flex-col gap-1">
        <h2 className="font-display text-h2">{title}</h2>
        {description ? <p className="text-body-sm text-text-secondary">{description}</p> : null}
      </div>
      {children}
    </section>
  );
}
