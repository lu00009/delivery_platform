// ESLint flat config for the shared packages (TypeScript + React, no Next.js).
import js from "@eslint/js";
import react from "eslint-plugin-react";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

/** @param {{ tsconfigRootDir: string }} options */
export function library({ tsconfigRootDir }) {
  return tseslint.config(
    { ignores: ["**/node_modules/**", "**/.next/**", "**/.turbo/**", "**/dist/**"] },
    js.configs.recommended,
    ...tseslint.configs.strictTypeChecked,
    {
      languageOptions: {
        globals: { ...globals.browser, ...globals.node },
        parserOptions: { projectService: true, tsconfigRootDir },
      },
    },
    {
      files: ["**/*.{ts,tsx}"],
      plugins: { react, "react-hooks": reactHooks },
      // Explicit, not "detect": packages without React (config) are linted too.
      settings: { react: { version: "19.3" } },
      rules: {
        ...react.configs.flat.recommended?.rules,
        ...react.configs.flat["jsx-runtime"]?.rules,
        ...reactHooks.configs.recommended.rules,
        "@typescript-eslint/consistent-type-imports": "error",
        "@typescript-eslint/no-unused-vars": [
          "error",
          { argsIgnorePattern: "^_", varsIgnorePattern: "^_" },
        ],
        "@typescript-eslint/restrict-template-expressions": [
          "error",
          { allowNumber: true },
        ],
        // Tokens never go to browser storage (AGENTS.md section 6).
        "no-restricted-globals": [
          "error",
          { name: "localStorage", message: "Tokens live in httpOnly cookies only." },
          { name: "sessionStorage", message: "Tokens live in httpOnly cookies only." },
        ],
      },
    },
    {
      files: ["**/*.{js,mjs,cjs}"],
      ...tseslint.configs.disableTypeChecked,
    },
    {
      // CommonJS config files (Tailwind preset, PostCSS).
      files: ["**/*.cjs"],
      languageOptions: { sourceType: "commonjs" },
      rules: { "@typescript-eslint/no-require-imports": "off" },
    },
  );
}
