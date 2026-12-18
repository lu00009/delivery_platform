/** Light or dark is chosen by `data-theme` on <html> (design/tokens/build/tokens.css). */
export const THEMES = ["system", "light", "dark"] as const;
export type ThemePreference = (typeof THEMES)[number];
/** Not a secret and not httpOnly: the theme toggle writes it from the browser. */
export const THEME_COOKIE = "ag_theme";

export function parseTheme(value: string | undefined): ThemePreference {
  return value === "light" || value === "dark" ? value : "system";
}

/** The `data-theme` value for <html>; none for "system" (tokens.css follows the OS). */
export function themeAttribute(theme: ThemePreference): "light" | "dark" | undefined {
  return theme === "system" ? undefined : theme;
}
