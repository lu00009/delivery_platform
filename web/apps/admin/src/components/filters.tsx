"use client";

import { Input } from "@adamago/ui/components/input";
import { Label } from "@adamago/ui/components/label";
import { cn } from "@adamago/ui/lib/cn";
import { useTranslations } from "next-intl";
import { type ReactNode, useEffect, useId, useState } from "react";

import { useUrlState } from "@/lib/url-state";

const SEARCH_DELAY_MS = 350;

/** A row of filters above a table. */
export function FilterBar({ children }: { children: ReactNode }) {
  return <div className="flex flex-wrap items-end gap-3">{children}</div>;
}

/** Free-text filter written to the URL param `name` after the admin stops typing. */
export function SearchFilter({ name = "q", label, placeholder }: { name?: string; label: string; placeholder?: string }) {
  const id = useId();
  const { get, set } = useUrlState();
  const current = get(name) ?? "";
  const [value, setValue] = useState(current);
  const [shown, setShown] = useState(current);

  // Follow the URL when it changes elsewhere (back button, "clear filters"):
  // state adjusted during render, as React recommends over an effect.
  if (current !== shown) {
    setShown(current);
    setValue(current);
  }

  useEffect(() => {
    if (value.trim() === current) return;
    const timer = setTimeout(() => {
      set({ [name]: value.trim() || null });
    }, SEARCH_DELAY_MS);
    return () => {
      clearTimeout(timer);
    };
  }, [value, current, name, set]);

  return (
    <div className="flex min-w-64 flex-1 flex-col gap-1">
      <Label htmlFor={id}>{label}</Label>
      <Input
        id={id}
        type="search"
        value={value}
        placeholder={placeholder}
        onChange={(event) => {
          setValue(event.target.value);
        }}
      />
    </div>
  );
}

export interface Option {
  value: string;
  label: string;
}

/** A select bound to the URL param `name`; the empty option clears it. */
export function SelectFilter({
  name,
  label,
  options,
  allLabel,
}: {
  name: string;
  label: string;
  options: Option[];
  allLabel?: string;
}) {
  const t = useTranslations("table");
  const id = useId();
  const { get, set } = useUrlState();
  return (
    <div className="flex flex-col gap-1">
      <Label htmlFor={id}>{label}</Label>
      <select
        id={id}
        className={selectClass}
        value={get(name) ?? ""}
        onChange={(event) => {
          set({ [name]: event.target.value || null });
        }}
      >
        <option value="">{allLabel ?? t("all")}</option>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </div>
  );
}

/** A date (YYYY-MM-DD) bound to the URL param `name`. */
export function DateFilter({ name, label }: { name: string; label: string }) {
  const id = useId();
  const { get, set } = useUrlState();
  return (
    <div className="flex flex-col gap-1">
      <Label htmlFor={id}>{label}</Label>
      <Input
        id={id}
        type="date"
        className="w-auto"
        value={get(name) ?? ""}
        onChange={(event) => {
          set({ [name]: event.target.value || null });
        }}
      />
    </div>
  );
}

export const selectClass = cn(
  "min-h-12 rounded-input border border-border bg-surface px-3 text-body text-text",
  "disabled:cursor-not-allowed disabled:opacity-40",
);
