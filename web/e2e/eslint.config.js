import { library } from "@adamago/config/eslint/library";

export default [
  ...library({ tsconfigRootDir: import.meta.dirname }),
  { ignores: ["playwright-report/**", "test-results/**"] },
];
