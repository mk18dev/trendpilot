#!/usr/bin/env node
/**
 * Phone-width layout check.
 *
 * jsdom cannot measure layout, so no unit test can see a page that scrolls
 * sideways on a 360px phone. This runs the real thing in Chrome against a
 * local preview of dist/ and fails if any route (or the static /report page)
 * is wider than its viewport.
 *
 *   node ../../C:/Users/.../tp-serve.mjs dist 4199
 *   PLAYWRIGHT_MODULE=<path to playwright> node scripts/layout-check.cjs http://127.0.0.1:4199
 *
 * Release check, not a CI gate: the repo does not ship Playwright.
 */
const path = require("node:path");
const { createRequire } = require("node:module");

const modulePath = process.env.PLAYWRIGHT_MODULE || "playwright";
let chromium;
try {
  const req = modulePath.startsWith(".") || modulePath.includes(":\\") || modulePath.includes(":/")
    ? createRequire(path.join(process.cwd(), "package.json"))
    : require;
  ({ chromium } = req(modulePath));
} catch (error) {
  console.error(`cannot load playwright from ${modulePath}: ${error.message}`);
  process.exit(2);
}

const BASE = (process.argv[2] || "http://127.0.0.1:4199").replace(/\/$/, "");
const ROUTES = ["امروز", "زاویه‌ها", "منابع", "استودیو", "تنظیمات"];

const overflow = () =>
  document.documentElement.scrollWidth - document.documentElement.clientWidth;

(async () => {
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  const results = [];
  let failures = 0;

  for (const width of [360, 390]) {
    const page = await browser.newPage({ viewport: { width, height: 844 } });
    await page.addInitScript(() => sessionStorage.setItem("trendpilot-boot-seen", "1"));
    await page.goto(`${BASE}/`, { waitUntil: "load" });
    await page.waitForSelector(".dock", { timeout: 20000 });

    for (const label of ROUTES) {
      await page.getByRole("button", { name: label, exact: true }).click();
      await page.waitForTimeout(700);
      const px = await page.evaluate(overflow);
      results.push({ width, route: label, overflow: px });
      if (px > 0) failures += 1;
    }
    await page.goto(`${BASE}/report.html`, { waitUntil: "load" });
    const reportPx = await page.evaluate(overflow);
    results.push({ width, route: "/report", overflow: reportPx });
    if (reportPx > 0) failures += 1;
    await page.close();
  }

  await browser.close();
  console.log(JSON.stringify({ base: BASE, results, ok: failures === 0 }, null, 2));
  if (failures) process.exit(1);
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
