"use client";

import { Input } from "@adamago/ui/components/input";
import { Label } from "@adamago/ui/components/label";
import { Select } from "@adamago/ui/components/select";
import { Search } from "lucide-react";
import { useTranslations } from "next-intl";
import { type ReactNode, useEffect, useId, useState } from "react";

import { useUrlState } from "@/lib/url-state";

const SEARCH_DELAY_MS = 350;

/** A row of filters above a table. */
export function FilterBar({ children }: { children: ReactNode }) {
  return <div className="flex flex-wrap items-end gap-x-3 gap-y-2 rounded-card border border-border bg-surface p-3">{children}</div>;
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
    <div className="flex w-full flex-col gap-1 sm:w-72">
      <Label htmlFor={id} className="text-caption text-text-secondary">{label}</Label>
      <span className="relative">
        <Search
          aria-hidden
          className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-text-secondary"
        />
        <Input
          id={id}
          type="search"
          className="pl-8"
          value={value}
          placeholder={placeholder}
          onChange={(event) => {
            setValue(event.target.value);
          }}
        />
      </span>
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
    <div className="flex min-w-36 flex-1 flex-col gap-1 sm:flex-none">
      <Label htmlFor={id} className="text-caption text-text-secondary">{label}</Label>
      <Select
        id={id}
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
      </Select>
    </div>
  );
}

/** A date (YYYY-MM-DD) bound to the URL param `name`. */
export function DateFilter({ name, label }: { name: string; label: string }) {
  const id = useId();
  const { get, set } = useUrlState();
  return (
    <div className="flex min-w-36 flex-1 flex-col gap-1 sm:flex-none">
      <Label htmlFor={id} className="text-caption text-text-secondary">{label}</Label>
      <Input
        id={id}
        type="date"
        value={get(name) ?? ""}
        onChange={(event) => {
          set({ [name]: event.target.value || null });
        }}
      />
    </div>
  );
}
