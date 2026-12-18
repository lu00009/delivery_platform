import { Label } from "@adamago/ui/components/label";
import type { ReactNode } from "react";

/** A labelled form control with an optional hint and error (the control gets `id`). */
export function Field({
  id,
  label,
  hint,
  error,
  children,
}: {
  id: string;
  label: string;
  hint?: string;
  error?: string | null;
  children: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-2">
      <Label htmlFor={id}>{label}</Label>
      {children}
      {hint && !error ? (
        <p id={`${id}-hint`} className="text-caption text-text-secondary">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={`${id}-error`} role="alert" className="text-body-sm text-error">
          {error}
        </p>
      ) : null}
    </div>
  );
}

export const textareaClass =
  "min-h-24 w-full rounded-input border border-border bg-surface p-3 text-body text-text aria-[invalid=true]:border-error";

export const selectClass =
  "min-h-12 w-full rounded-input border border-border bg-surface px-3 text-body text-text aria-[invalid=true]:border-error";
