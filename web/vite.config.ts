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
    // e2e/*.spec.ts belongs to Playwright against the built app; vitest would
    // try to import @playwright/test and fail on its test() signature.
    exclude: ["e2e/**", "node_modules/**"],
    // The angles view is a lazy chunk that transforms and mounts 48 cards.
    // Under parallel workers on a busy machine it occasionally outran the
    // default 5s per-test timeout, so the suite failed on speed, not behaviour.
    testTimeout: 30000,
    // Nine worker processes (one per CPU) each hold a jsdom + React tree. On a
    // 16GB laptop already running another stack, spawn itself timed out and
    // whole files were skipped. Two workers keep the run deterministic; the
    // suite is small enough that the wall time is still about half a minute.
    maxWorkers: 2,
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
