import { defineConfig } from "@playwright/test";

// The e2e suite runs against the built app, not the source tree: the point is
// that the artifact Vercel serves still navigates, cites and passes axe. One
// worker keeps it under the memory a 2-core runner has.
const port = Number(process.env.PW_PORT || 4173);

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["github"]] : [["list"]],
  use: {
    baseURL: `http://localhost:${port}`,
    viewport: { width: 390, height: 844 },
    trace: "retain-on-failure",
  },
  webServer: {
    // A developer machine often has another preview on 4173; reusing it would
    // run the suite against a different app. PW_PORT moves both the server and
    // the baseURL together instead.
    command: `npm run preview -- --strictPort --port ${port}`,
    url: `http://localhost:${port}`,
    reuseExistingServer: false,
    timeout: 120_000,
  },
});

