"use client";

import { X } from "lucide-react";
import { useTranslations } from "next-intl";
import { type ReactNode, useEffect, useId, useRef } from "react";

import { cn } from "../lib/cn";
import { IconButton } from "./icon-button";

const SIZES = { sm: "max-w-md", md: "max-w-lg", lg: "max-w-2xl" } as const;

/**
 * The one modal of the web apps, on the native <dialog>: focus trap, Escape
 * and the backdrop for free. The content mounts when it opens, so a form
 * inside starts fresh. Put the buttons in a DialogFooter.
 */
export function Dialog({
  open,
  onClose,
  title,
  description,
  size = "sm",
  closeOnBackdrop = false,
  className,
  children,
}: {
  open: boolean;
  /** Closed by the person: Escape, the X, or the backdrop. */
  onClose: () => void;
  title: string;
  description?: string;
  size?: keyof typeof SIZES;
  /** Only where nothing typed can be lost. */
  closeOnBackdrop?: boolean;
  className?: string;
  children: ReactNode;
}) {
  const t = useTranslations("common");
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
      onClick={(event) => {
        if (closeOnBackdrop && event.target === ref.current) onClose();
      }}
      className={cn(
        "m-auto max-h-[90dvh] w-[calc(100vw-2rem)] overflow-y-auto rounded-sheet border border-border bg-surface whitespace-normal p-0 text-left text-body-sm font-normal text-text shadow-float backdrop:bg-black/40",
        SIZES[size],
        className,
      )}
    >
      {open ? (
        <div className="flex flex-col gap-4 p-5">
          <div className="flex items-start justify-between gap-4">
            <div className="flex min-w-0 flex-col gap-1">
              <h2 id={titleId} className="font-display text-h2">
                {title}
              </h2>
              {description ? <p className="text-body-sm text-text-secondary">{description}</p> : null}
            </div>
            <span className="-mr-2 -mt-1 shrink-0">
              <IconButton size="sm" label={t("close")} onClick={onClose}>
                <X aria-hidden />
              </IconButton>
            </span>
          </div>
          {children}
        </div>
      ) : null}
    </dialog>
  );
}

/** The dialog's buttons: right-aligned, the confirming one last. */
export function DialogFooter({ children }: { children: ReactNode }) {
  return <div className="flex flex-wrap justify-end gap-2 pt-1">{children}</div>;
}
