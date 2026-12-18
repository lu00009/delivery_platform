import { library } from "@adamago/config/eslint/library";

export default [
  ...library({ tsconfigRootDir: import.meta.dirname }),
  // Copied from design/ by scripts/sync-design.mjs.
  { ignores: ["src/design/**"] },
];
