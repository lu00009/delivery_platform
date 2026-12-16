import type { ReactNode } from "react";

/** Top bar of the signed-in pages: the app's name, then its controls. */
export function AppHeader({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <header className="border-b border-border bg-surface">
      <div className="mx-auto flex w-full max-w-5xl items-center justify-between gap-4 px-4 py-2 md:px-8">
        <span className="font-display text-title">{title}</span>
        <div className="flex items-center gap-2">{children}</div>
      </div>
    </header>
  );
}
