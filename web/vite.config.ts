import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  base: "./",
  build: {
    target: "es2022",
    assetsInlineLimit: 0,
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: false,
    restoreMocks: true,
    coverage: {
      provider: "v8",
      reporter: ["text-summary"],
      // main.tsx only mounts the tree; every other line must be reachable.
      exclude: ["src/test/**", "src/main.tsx"],
      // Measured 2026-12-08: 64.5% statements, 54.8% branches, 53.5% functions.
      // Kept ~4 points lower than the local run because the CI runner measures
      // slightly differently; the point is to catch a real drop, not to flake.
      thresholds: { statements: 60, branches: 50, functions: 50, lines: 60 },
    },
  },
});
