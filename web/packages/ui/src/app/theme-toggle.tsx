"use client";

import { useTranslations } from "next-intl";
import { useId, useState } from "react";

import { cn } from "../lib/cn";
import { parseTheme, THEME_COOKIE, themeAttribute, THEMES, type ThemePreference } from "../lib/theme";

/**
 * System / light / dark. The choice is kept in a cookie so the server renders
 * <html data-theme> directly: no flash and no inline script.
 */
export function ThemeToggle({ initial, className }: { initial: ThemePreference; className?: string }) {
  const t = useTranslations("theme");
  const [theme, setTheme] = useState<ThemePreference>(initial);
  const id = useId();

  return (
    <div className={cn("flex items-center gap-2", className)}>
      <label htmlFor={id} className="sr-only">
        {t("label")}
      </label>
      <select
        id={id}
        value={theme}
        onChange={(event) => {
          const next = parseTheme(event.target.value);
          setTheme(next);
          document.cookie = `${THEME_COOKIE}=${next}; path=/; max-age=31536000; samesite=lax`;
          const attribute = themeAttribute(next);
          if (attribute) document.documentElement.dataset.theme = attribute;
          else delete document.documentElement.dataset.theme;
        }}
        className="min-h-12 rounded-input border border-border bg-surface px-3 text-body-sm text-text"
      >
        {THEMES.map((value) => (
          <option key={value} value={value}>
            {t(value)}
          </option>
        ))}
      </select>
    </div>
  );
}
