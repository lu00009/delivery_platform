import type { Config } from "tailwindcss";

declare const ui: {
  /** The AdamaGo token preset, for `presets`. */
  preset: Config;
  /** Glob of this package's components, for the app's `content`. */
  content: string;
};
export = ui;
