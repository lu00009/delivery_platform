"use client";

import { type ReactNode, useEffect, useId, useRef } from "react";

/** A modal (native <dialog>: focus trap, Escape, backdrop) shown while `open`. */
export function Dialog({
  open,
  onClose,
  title,
  description,
  children,
  wide,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  description?: string;
  children: ReactNode;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    if (open && !element.open) element.showModal();
    if (!open && element.open) element.close();
  }, [open]);
  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onClose={onClose}
      className={`w-full ${wide ? "max-w-2xl" : "max-w-md"} rounded-card border border-border bg-surface p-0 text-text backdrop:bg-text/40`}
    >
      {open ? (
        <div className="flex flex-col gap-4 p-6">
          <div className="flex flex-col gap-1">
            <h2 id={titleId} className="font-display text-h2">
              {title}
            </h2>
            {description ? <p className="text-body-sm text-text-secondary">{description}</p> : null}
          </div>
          {children}
        </div>
      ) : null}
    </dialog>
  );
}
