"use client";

import { cn } from "@adamago/ui/lib/cn";

/** An on/off switch (role="switch"). */
export function Switch({
  checked,
  onChange,
  label,
  disabled,
  className,
}: {
  checked: boolean;
  onChange: (checked: boolean) => void;
  label: string;
  disabled?: boolean;
  className?: string;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => {
        onChange(!checked);
      }}
      className={cn(
        "relative inline-flex h-5 w-9 shrink-0 items-center rounded-chip coarse:h-7 coarse:w-12 transition-colors disabled:opacity-40",
        checked ? "bg-success" : "bg-border-strong",
        className,
      )}
    >
      <span
        aria-hidden
        className={cn(
          "inline-block size-4 rounded-chip bg-surface transition-transform coarse:size-5",
          checked ? "translate-x-[18px] coarse:translate-x-6" : "translate-x-0.5 coarse:translate-x-1",
        )}
      />
    </button>
  );
}
