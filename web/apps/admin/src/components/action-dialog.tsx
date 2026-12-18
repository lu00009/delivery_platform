"use client";

import { Button } from "@adamago/ui/components/button";
import { Label } from "@adamago/ui/components/label";
import { useTranslations } from "next-intl";
import { type ReactNode, type SubmitEvent, useEffect, useId, useRef, useState } from "react";

interface ActionDialogProps {
  /** The button that opens the dialog. */
  trigger: (open: () => void) => ReactNode;
  title: string;
  description?: string;
  confirmLabel: string;
  destructive?: boolean;
  /** Ask for a reason (required, up to `reasonMaxLength` characters). */
  reason?: { label: string; maxLength: number };
  pending: boolean;
  /** Resolves when the action succeeded (the dialog closes); rejects to keep it open. */
  onConfirm: (reason: string | null) => Promise<unknown>;
}

/** A confirmation dialog (native <dialog>), optionally asking for a reason. */
export function ActionDialog({
  trigger,
  title,
  description,
  confirmLabel,
  destructive,
  reason,
  pending,
  onConfirm,
}: ActionDialogProps) {
  const t = useTranslations("actions");
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const reasonId = useId();
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isOpen, setIsOpen] = useState(false);

  // The <dialog> follows `isOpen` (showModal makes it modal: focus trap, Escape, backdrop).
  useEffect(() => {
    const element = dialog.current;
    if (!element) return;
    if (isOpen && !element.open) element.showModal();
    if (!isOpen && element.open) element.close();
  }, [isOpen]);

  function open() {
    setText("");
    setError(null);
    setIsOpen(true);
  }

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (reason && !text.trim()) {
      setError(t("reasonRequired"));
      return;
    }
    onConfirm(reason ? text.trim() : null)
      .then(() => {
        setIsOpen(false);
      })
      .catch(() => {
        // The mutation's toast shows the error; the dialog stays open.
      });
  }

  return (
    <>
      {trigger(open)}
      <dialog
        ref={dialog}
        aria-labelledby={titleId}
        onClose={() => {
          setIsOpen(false);
        }}
        className="w-full max-w-md rounded-card border border-border bg-surface p-0 text-text backdrop:bg-text/40"
      >
        <form method="dialog" onSubmit={submit} className="flex flex-col gap-4 p-6">
          <h2 id={titleId} className="font-display text-h2">
            {title}
          </h2>
          {description ? <p className="text-body-sm text-text-secondary">{description}</p> : null}
          {reason ? (
            <div className="flex flex-col gap-2">
              <Label htmlFor={reasonId}>{reason.label}</Label>
              <textarea
                id={reasonId}
                rows={4}
                maxLength={reason.maxLength}
                value={text}
                aria-invalid={error ? true : undefined}
                className="rounded-input border border-border bg-surface p-3 text-body aria-[invalid=true]:border-error"
                onChange={(event) => {
                  setText(event.target.value);
                }}
              />
              {error ? (
                <p role="alert" className="text-body-sm text-error">
                  {error}
                </p>
              ) : null}
            </div>
          ) : null}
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
      </dialog>
    </>
  );
}
