"use client";

import { Input } from "@adamago/ui/components/input";
import { Label } from "@adamago/ui/components/label";
import { cn } from "@adamago/ui/lib/cn";
import { useQuery } from "@tanstack/react-query";
import { X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useId, useState } from "react";

import { useUrlState } from "@/lib/url-state";

export interface PickerOption {
  id: string;
  label: string;
  detail?: string;
}

const SEARCH_DELAY_MS = 300;

interface EntityPickerProps {
  label: string;
  placeholder?: string;
  /** The selected id, or null. */
  value: string | null;
  onChange: (option: PickerOption | null) => void;
  /** Distinguishes the cached searches of different pickers. */
  kind: string;
  /** Up to ~10 matches for the typed text. */
  search: (text: string) => Promise<PickerOption[]>;
  /** The label of an id selected elsewhere (from the URL). */
  resolve: (id: string) => Promise<string>;
  /** In a filter bar: the small label of the other filters, not a form's. */
  filter?: boolean;
}

/** Search-and-pick one merchant, courier, … by name; shows the pick as a removable chip. */
export function EntityPicker({ label, placeholder, value, onChange, kind, search, resolve, filter = false }: EntityPickerProps) {
  const labelClass = filter ? "text-caption text-text-secondary" : "text-label";
  const t = useTranslations("picker");
  const id = useId();
  const listId = useId();
  const [text, setText] = useState("");
  const [term, setTerm] = useState("");

  useEffect(() => {
    const timer = setTimeout(() => {
      setTerm(text.trim());
    }, SEARCH_DELAY_MS);
    return () => {
      clearTimeout(timer);
    };
  }, [text]);

  const results = useQuery({
    queryKey: ["admin", "picker", kind, term],
    queryFn: () => search(term),
    enabled: value === null && term.length > 0,
    staleTime: 30_000,
  });
  const selected = useQuery({
    queryKey: ["admin", "picker", kind, "label", value],
    queryFn: () => resolve(value ?? ""),
    enabled: value !== null,
    staleTime: Infinity,
  });

  if (value !== null) {
    return (
      <div className={cn("flex flex-col", filter ? "gap-1" : "gap-1.5")}>
        <span className={labelClass}>{label}</span>
        <span className="inline-flex min-h-control items-center gap-2 rounded-input border border-border-strong bg-surface-2 pl-3 pr-1 text-body-sm">
          <span className="truncate">{selected.data ?? (selected.isError ? value : t("loading"))}</span>
          <button
            type="button"
            className="rounded-chip p-1 hover:bg-surface"
            aria-label={t("clear", { label })}
            onClick={() => {
              setText("");
              setTerm("");
              onChange(null);
            }}
          >
            <X aria-hidden className="size-4" />
          </button>
        </span>
      </div>
    );
  }

  const options = results.data ?? [];
  const showList = term.length > 0;
  return (
    <div className={cn("relative flex min-w-56 flex-col", filter ? "gap-1" : "gap-1.5")}>
      <Label htmlFor={id} className={labelClass}>{label}</Label>
      <Input
        id={id}
        type="search"
        value={text}
        placeholder={placeholder ?? t("placeholder")}
        aria-controls={listId}
        autoComplete="off"
        onChange={(event) => {
          setText(event.target.value);
        }}
      />
      {showList ? (
        <ul
          id={listId}
          className="absolute top-full z-20 mt-1 max-h-72 w-full overflow-y-auto rounded-card border border-border bg-surface py-1 shadow-float"
        >
          {results.isPending ? <li className="px-3 py-2 text-body-sm text-text-secondary">{t("searching")}</li> : null}
          {results.isError ? <li className="px-3 py-2 text-body-sm text-error">{t("error")}</li> : null}
          {results.isSuccess && options.length === 0 ? (
            <li className="px-3 py-2 text-body-sm text-text-secondary">{t("noMatches")}</li>
          ) : null}
          {options.map((option) => (
            <li key={option.id}>
              <button
                type="button"
                className="flex w-full flex-col items-start px-3 py-2 text-left hover:bg-bg"
                onClick={() => {
                  setText("");
                  setTerm("");
                  onChange(option);
                }}
              >
                <span className="text-body-sm">{option.label}</span>
                {option.detail ? <span className="text-caption text-text-secondary">{option.detail}</span> : null}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

/** An EntityPicker bound to the URL param `name` (a table filter). */
export function EntityFilter({ name, ...props }: Omit<EntityPickerProps, "value" | "onChange" | "filter"> & { name: string }) {
  const { get, set } = useUrlState();
  return (
    <EntityPicker
      filter
      {...props}
      value={get(name) ?? null}
      onChange={(option) => {
        set({ [name]: option?.id ?? null });
      }}
    />
  );
}
