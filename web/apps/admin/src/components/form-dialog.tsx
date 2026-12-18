"use client";

import { Button } from "@adamago/ui/components/button";
import { useTranslations } from "next-intl";
import { type ReactNode, type SubmitEvent, useEffect, useId, useRef, useState } from "react";

interface FormDialogProps {
  /** The button that opens the dialog (omit when the caller controls `open`). */
  trigger?: (open: () => void) => ReactNode;
  /** Controlled mode: the caller opens the dialog (onOpen is not called then). */
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  title: string;
  description?: string;
  confirmLabel: string;
  destructive?: boolean;
  pending: boolean;
  /** Called each time the dialog opens: reset the form's state here. */
  onOpen?: () => void;
  /** Called when the dialog closes (submitted, cancelled or Escape). */
  onClose?: () => void;
  /**
   * Validate and submit. Return false when the form is invalid (the dialog
   * stays open, the form shows its errors); resolve to close it, reject to
   * keep it open (the mutation's toast shows the error).
   */
  onSubmit: () => false | Promise<unknown>;
  children: ReactNode;
  /** Wider dialog for long forms. */
  wide?: boolean;
}

/** A modal form (native <dialog>): the fields are `children`, owned by the caller. */
export function FormDialog({
  trigger,
  title,
  description,
  confirmLabel,
  destructive,
  pending,
  onOpen,
  onClose,
  onSubmit,
  children,
  wide,
  open: controlledOpen,
  onOpenChange,
}: FormDialogProps) {
  const t = useTranslations("actions");
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const [ownOpen, setOwnOpen] = useState(false);
  const isOpen = controlledOpen ?? ownOpen;
  function setIsOpen(value: boolean) {
    if (controlledOpen === undefined) setOwnOpen(value);
    onOpenChange?.(value);
  }

  useEffect(() => {
    const element = dialog.current;
    if (!element) return;
    if (isOpen && !element.open) element.showModal();
    if (!isOpen && element.open) element.close();
  }, [isOpen]);

  function open() {
    onOpen?.();
    setIsOpen(true);
  }

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const result = onSubmit();
    if (result === false) return;
    result
      .then(() => {
        setIsOpen(false);
      })
      .catch(() => {
        // The mutation's toast shows the error; the dialog stays open.
      });
  }

  return (
    <>
      {trigger?.(open)}
      <dialog
        ref={dialog}
        aria-labelledby={titleId}
        onClose={() => {
          if (isOpen) setIsOpen(false);
          onClose?.();
        }}
        className={`w-full ${wide ? "max-w-2xl" : "max-w-md"} rounded-card border border-border bg-surface p-0 text-text backdrop:bg-text/40`}
      >
        {isOpen ? (
          <form method="dialog" noValidate onSubmit={submit} className="flex flex-col gap-4 p-6">
            <h2 id={titleId} className="font-display text-h2">
              {title}
            </h2>
            {description ? <p className="text-body-sm text-text-secondary">{description}</p> : null}
            {children}
            <div className="flex justify-end gap-2">
              <Button
                type="button"
                variant="ghost"
                onClick={() => {
                  setIsOpen(false);
                }}
              >
                {t("cancel")}
              </Button>
              <Button type="submit" variant={destructive ? "destructive" : "primary"} disabled={pending}>
                {confirmLabel}
              </Button>
            </div>
          </form>
        ) : null}
      </dialog>
    </>
  );
}

/** A labelled form field with an optional hint and error. */
export function Field({
  label,
  hint,
  error,
  children,
}: {
  label: string;
  hint?: string;
  error?: string | null;
  children: (props: { id: string; "aria-invalid": true | undefined; "aria-describedby": string | undefined }) => ReactNode;
}) {
  const id = useId();
  const hintId = useId();
  const errorId = useId();
  const describedBy = [hint ? hintId : null, error ? errorId : null].filter(Boolean).join(" ") || undefined;
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-body-sm font-semibold">
        {label}
      </label>
      {children({ id, "aria-invalid": error ? true : undefined, "aria-describedby": describedBy })}
      {hint ? (
        <p id={hintId} className="text-caption text-text-secondary">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={errorId} role="alert" className="text-caption text-error">
          {error}
        </p>
      ) : null}
    </div>
  );
}

export const textareaClass =
  "rounded-input border border-border bg-surface p-3 text-body aria-[invalid=true]:border-error";
