import { defineConfig } from "vite";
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
      // Measured 2026-12-08: 65.5% statements, 65.5% lines, 54.2% branches,
      // 53.5% functions. The floor sits ~2 points lower so a real regression
      // fails while an unrelated edit does not.
      thresholds: { statements: 63, branches: 51, functions: 51, lines: 63 },
    },
  },
});
