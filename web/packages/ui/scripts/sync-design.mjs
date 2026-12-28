#!/usr/bin/env node
// Copy the generated design tokens and the bundled fonts from design/ into
// src/design/ (git-ignored), like mobile/tool/sync_design.sh does for Flutter:
//   design/tokens/build/tokens.css          -> src/design/tokens.css
//   design/tokens/build/tailwind-preset.js  -> src/design/tailwind-preset.cjs
//   design/tokens/build/item-icon.tsx       -> src/design/item-icon.tsx
//   design/icons/*.webp                     -> src/design/item-icons/*.webp
//   design/fonts/<Family>/*                 -> src/design/fonts/<Family>/*
// Runs on `pnpm install` and as this package's `build`, which Turborepo runs
// before every app's build, lint and typecheck.
import { copyFileSync, mkdirSync, readdirSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const packageDir = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const designDir = resolve(packageDir, "../../../design");
const outDir = join(packageDir, "src/design");

function copy(from, to) {
  mkdirSync(dirname(to), { recursive: true });
  copyFileSync(from, to);
}

copy(join(designDir, "tokens/build/tokens.css"), join(outDir, "tokens.css"));
// .cjs: the preset is CommonJS and this package is "type": "module".
copy(join(designDir, "tokens/build/tailwind-preset.js"), join(outDir, "tailwind-preset.cjs"));
copy(join(designDir, "tokens/build/item-icon.tsx"), join(outDir, "item-icon.tsx"));
const iconsDir = join(designDir, "icons");
for (const file of readdirSync(iconsDir)) {
  if (file.endsWith(".webp")) copy(join(iconsDir, file), join(outDir, "item-icons", file));
}
const fontsDir = join(designDir, "fonts");
for (const family of readdirSync(fontsDir, { withFileTypes: true })) {
  if (!family.isDirectory()) continue;
  for (const file of readdirSync(join(fontsDir, family.name))) {
    copy(join(fontsDir, family.name, file), join(outDir, "fonts", family.name, file));
  }
}
console.log(`@adamago/ui: copied design tokens and fonts into ${outDir}`);
