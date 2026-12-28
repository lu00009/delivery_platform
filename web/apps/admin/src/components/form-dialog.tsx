"use client";

import { Button } from "@adamago/ui/components/button";
import { Dialog, DialogFooter } from "@adamago/ui/components/dialog";
import { useTranslations } from "next-intl";
import { type ReactNode, type SubmitEvent, useState } from "react";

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

/** A modal form: the fields are `children`, owned by the caller. */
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
  const [ownOpen, setOwnOpen] = useState(false);
  const isOpen = controlledOpen ?? ownOpen;
  function setIsOpen(value: boolean) {
    if (controlledOpen === undefined) setOwnOpen(value);
    onOpenChange?.(value);
  }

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
      <Dialog
        open={isOpen}
        onClose={() => {
          if (isOpen) setIsOpen(false);
          onClose?.();
        }}
        title={title}
        description={description}
        size={wide ? "lg" : "sm"}
      >
        <form noValidate onSubmit={submit} className="flex flex-col gap-4">
          {children}
          <DialogFooter>
            <Button
              type="button"
              variant="secondary"
              onClick={() => {
                setIsOpen(false);
              }}
            >
              {t("cancel")}
            </Button>
            <Button type="submit" variant={destructive ? "destructive" : "primary"} disabled={pending}>
              {confirmLabel}
            </Button>
          </DialogFooter>
        </form>
      </Dialog>
    </>
  );
}
