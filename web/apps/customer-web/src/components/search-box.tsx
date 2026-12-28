"use client";

import { cn } from "@adamago/ui/lib/cn";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { Search } from "lucide-react";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useId } from "react";

/** A search field that opens the search page (a plain GET form before the scripts load). */
export function SearchBox({ size = "default", className }: { size?: "default" | "lg"; className?: string }) {
  const t = useTranslations("search");
  const router = useRouter();
  const id = useId();
  const large = size === "lg";
  return (
    <form
      role="search"
      action="/search"
      className={cn("relative flex items-center", className)}
      onSubmit={(event) => {
        event.preventDefault();
        const q = new FormData(event.currentTarget).get("q");
        const text = typeof q === "string" ? q.trim() : "";
        router.push(text ? `/search?q=${encodeURIComponent(text)}` : "/search");
      }}
    >
      <label htmlFor={id} className="sr-only">
        {t("label")}
      </label>
      <Search
        className={cn("pointer-events-none absolute text-text-secondary", large ? "left-4 size-5" : "left-3 size-4")}
        aria-hidden
      />
      <Input
        id={id}
        name="q"
        type="search"
        enterKeyHint="search"
        maxLength={100}
        placeholder={t("placeholder")}
        className={large ? "h-14 pl-12 pr-28 text-body" : "pl-9"}
      />
      {large ? (
        <Button type="submit" className="absolute right-2 min-h-10 coarse:min-h-10">
          {t("title")}
        </Button>
      ) : null}
    </form>
  );
}
