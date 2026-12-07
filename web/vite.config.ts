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
      thresholds: { statements: 60, branches: 48, functions: 50, lines: 60 },
    },
  },
});
