// Tailwind preset for the apps: the AdamaGo design tokens (copied from
// design/tokens/build by scripts/sync-design.mjs) plus the glob of this
// package's components, which each app adds to its own `content`.
//
//   // apps/<app>/tailwind.config.ts
//   import ui from "@adamago/ui/tailwind";
//   export default { presets: [ui.preset], content: ["./src/**/*.{ts,tsx}", ui.content] };
const path = require("node:path");

const tokens = require("./src/design/tailwind-preset.cjs");

/** @type {import('tailwindcss').Config} */
const preset = {
  presets: [tokens],
  content: [],
};

module.exports = {
  preset,
  content: path.join(__dirname, "src/**/*.{ts,tsx}"),
};
