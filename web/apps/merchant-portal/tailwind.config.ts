import ui from "@adamago/ui/tailwind";
import type { Config } from "tailwindcss";

export default {
  presets: [ui.preset],
  content: ["./src/**/*.{ts,tsx}", ui.content],
} satisfies Config;
