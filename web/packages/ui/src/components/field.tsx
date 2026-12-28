"use client";

import { type ReactNode, useId } from "react";

import { cn } from "../lib/cn";
import { Label } from "./label";

/** Spread these on the control of a Field. */
export interface FieldControlProps {
  id: string;
  "aria-invalid": true | undefined;
  "aria-required": true | undefined;
  "aria-describedby": string | undefined;
}

interface FieldProps {
  label: string;
  hint?: string;
  error?: string | null;
  required?: boolean;
  className?: string;
  /** The control's id, when `children` is a plain element that sets it itself. */
  id?: string;
  children: ReactNode | ((props: FieldControlProps) => ReactNode);
}

/** A form control with its label above, and its hint or error below. */
export function Field({ label, hint, error, required = false, className, id, children }: FieldProps) {
  const ownId = useId();
  const controlId = id ?? ownId;
  const hintId = `${controlId}-hint`;
  const errorId = `${controlId}-error`;
  const describedBy = [hint ? hintId : null, error ? errorId : null].filter(Boolean).join(" ") || undefined;
  return (
    <div className={cn("flex min-w-0 flex-col gap-1.5", className)}>
      <Label htmlFor={controlId} required={required}>
        {label}
      </Label>
      {typeof children === "function"
        ? children({
            id: controlId,
            "aria-invalid": error ? true : undefined,
            "aria-required": required ? true : undefined,
            "aria-describedby": describedBy,
          })
        : children}
      {hint ? (
        <p id={hintId} className="text-caption font-normal text-text-secondary">
          {hint}
        </p>
      ) : null}
      {error ? <FieldError id={errorId}>{error}</FieldError> : null}
    </div>
  );
}

/** A validation message, read out when it appears. */
export function FieldError({ id, className, children }: { id?: string; className?: string; children: ReactNode }) {
  return (
    <p id={id} role="alert" className={cn("text-caption text-error", className)}>
      {children}
    </p>
  );
}
