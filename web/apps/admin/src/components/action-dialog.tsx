"use client";

import { Textarea } from "@adamago/ui/components/textarea";
import { Button } from "@adamago/ui/components/button";
import { Dialog, DialogFooter } from "@adamago/ui/components/dialog";
import { Field } from "@adamago/ui/components/field";
import { useTranslations } from "next-intl";
import { type ReactNode, type SubmitEvent, useState } from "react";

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

/** A confirmation dialog optionally asking for a reason. */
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
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isOpen, setIsOpen] = useState(false);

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
      <Dialog
        open={isOpen}
        onClose={() => {
          setIsOpen(false);
        }}
        title={title}
        description={description}
      >
        <form noValidate onSubmit={submit} className="flex flex-col gap-4">
          {reason ? (
            <Field label={reason.label} error={error} required>
              {(props) => (
                <Textarea
                  {...props}
                  maxLength={reason.maxLength}
                  value={text}
                  onChange={(event) => {
                    setText(event.target.value);
                  }}
                />
              )}
            </Field>
          ) : null}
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
