import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

export default defineConfig([
  ...nextVitals,
  ...nextTs,
  // kit/ is the app's code, copied (ADR 0038): the app's lint checks it
  globalIgnores([".next/**", "out/**", "build/**", "next-env.d.ts", "kit/**"]),
]);
