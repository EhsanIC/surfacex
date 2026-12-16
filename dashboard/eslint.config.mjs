import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  // Override default ignores of eslint-config-next.
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
    // Vendored Three.js builds (MIT) — imported by particle-field.tsx.
    "lib/three.module.js",
    "lib/three.core.js",
  ]),
  {
    // Data fetching on mount is intentional in these client-side resources.
    files: ["hooks/**/*.ts", "components/templates/app-shell.tsx"],
    rules: {
      "react-hooks/set-state-in-effect": "off",
    },
  },
]);

export default eslintConfig;
