// Tailwind preset for the apps: the AdamaGo design tokens (copied from
// design/tokens/build by scripts/sync-design.mjs), the web control sizes, plus
// the glob of this package's components, which each app adds to its own `content`.
//
//   // apps/<app>/tailwind.config.ts
//   import ui from "@adamago/ui/tailwind";
//   export default { presets: [ui.preset], content: ["./src/**/*.{ts,tsx}", ui.content] };
const path = require("node:path");

const plugin = require("tailwindcss/plugin");

const tokens = require("./src/design/tailwind-preset.cjs");

// Heights of buttons, inputs and rows: compact with a mouse, 40-48 px where a
// finger does the pointing (the variables are set in src/styles.css).
const control = {
  "control-sm": "var(--ag-control-sm)",
  control: "var(--ag-control)",
  "control-lg": "var(--ag-control-lg)",
};

/** @type {import('tailwindcss').Config} */
const preset = {
  presets: [tokens],
  content: [],
  theme: { extend: { minHeight: control, height: control, width: control, size: control } },
  plugins: [
    plugin(({ addVariant }) => {
      // `coarse:text-body`: only on touch screens, e.g. 16 px inputs, which keep iOS from zooming in.
      addVariant("coarse", "@media (pointer: coarse)");
    }),
  ],
};

module.exports = {
  preset,
  content: path.join(__dirname, "src/**/*.{ts,tsx}"),
};
