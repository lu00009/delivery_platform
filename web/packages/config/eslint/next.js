// ESLint flat config for the Next.js apps: the library rules plus Next.js's.
import nextPlugin from "@next/eslint-plugin-next";

import { library } from "./library.js";

/** @param {{ tsconfigRootDir: string }} options */
export function next({ tsconfigRootDir }) {
  return [
    ...library({ tsconfigRootDir }),
    {
      plugins: { "@next/next": nextPlugin },
      rules: {
        ...nextPlugin.configs.recommended.rules,
        ...nextPlugin.configs["core-web-vitals"].rules,
      },
    },
    { ignores: ["next-env.d.ts"] },
  ];
}
