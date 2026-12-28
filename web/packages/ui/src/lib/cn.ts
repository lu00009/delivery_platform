import { type ClassValue, clsx } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

// Teach tailwind-merge the token class names, or it would take `text-h1`
// (a font size) and `text-text` (a color) for the same group and drop one.
const twMerge = extendTailwindMerge({
  extend: {
    classGroups: {
      "font-size": [{ text: ["display", "h1", "h2", "title", "label", "body", "body-sm", "caption"] }],
      rounded: [{ rounded: ["input", "button", "card", "sheet", "chip"] }],
      "rounded-t": [{ "rounded-t": ["input", "button", "card", "sheet", "chip"] }],
      shadow: [{ shadow: ["float"] }],
      "min-h": [{ "min-h": ["control-sm", "control", "control-lg"] }],
      h: [{ h: ["control-sm", "control", "control-lg"] }],
      size: [{ size: ["control-sm", "control", "control-lg"] }],
      w: [{ w: ["control-sm", "control", "control-lg"] }],
      "font-family": [{ font: ["display", "sans", "ethiopic"] }],
    },
  },
});

/** shadcn/ui's class joiner, aware of the AdamaGo tokens. */
export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}
