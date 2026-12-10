#!/usr/bin/env node
/**
 * Browser check for the splash contract.
 *
 * The unit tests use fake timers; this script measures the real thing inside the
 * page (a MutationObserver, not Playwright's click timestamp). It needs Chrome
 * and a local preview of dist/:
 *
 *   node ../../C:/Users/.../tp-serve.mjs dist 4199
 *   PLAYWRIGHT_MODULE=<path to playwright> node scripts/splash-check.cjs http://127.0.0.1:4199
 *
 * It is a release check, not a CI gate: the repo does not ship Playwright.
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

const URL_UNDER_TEST = process.argv[2] || "http://127.0.0.1:4199/";

const INIT = () => {
  window.__tpStart = performance.now();
  window.__tpSplash = { seen: false, removed: null };
  const check = () => {
    const node = document.querySelector('[data-testid="boot-splash"]');
    if (node) {
      window.__tpSplash.seen = true;
    } else if (window.__tpSplash.seen && window.__tpSplash.removed === null) {
      window.__tpSplash.removed = performance.now();
      observer.disconnect();
    }
  };
  const observer = new MutationObserver(check);
  // documentElement may not exist yet when an init script runs; document does.
  observer.observe(document, { childList: true, subtree: true });
};

async function read(page) {
  await page.waitForFunction(() => window.__tpSplash && window.__tpSplash.removed !== null, {
    timeout: 15000,
  });
  const result = await page.evaluate(() => ({
    seen: window.__tpSplash.seen,
    removed: window.__tpSplash.removed,
    start: window.__tpStart,
    text: document.body.textContent || "",
    splashGone: !document.querySelector('[data-testid="boot-splash"]'),
  }));
  return { dwell: Math.round(result.removed - result.start), gone: result.splashGone };
}

async function inspectExtras(context) {
  const page = await context.newPage();
  await page.addInitScript(() => {
    window.sessionStorage.setItem("trendpilot-boot-seen", "0");
  });
  await page.goto(URL_UNDER_TEST, { waitUntil: "domcontentloaded" });
  const box = await page.locator('[data-testid="boot-skip"]').boundingBox();
  const bar = await page.locator('[role="progressbar"]').first().evaluate((node) => ({
    now: node.getAttribute("aria-valuenow"),
    text: node.getAttribute("aria-valuetext"),
  }));
  const text = await page.evaluate(() => document.body.textContent || "");
  const visible = {
    percent: /[٪%]/.test(text),
    step: /گام\s*\d/.test(text),
    wordSkip: text.includes("رد کردن"),
    ariaValuenow: bar.now,
    ariaValuetext: bar.text,
  };
  // Manual close: a pointerdown on the layer must end it quickly.
  const before = Date.now();
  await page.mouse.click(20, 20);
  await page.waitForFunction(() => !document.querySelector('[data-testid="boot-splash"]'), {
    timeout: 5000,
  });
  const manual = Date.now() - before;
  await page.close();
  return {
    skip_button: box ? { width: Math.round(box.width), height: Math.round(box.height) } : null,
    visible,
    manual_close_ms: manual,
  };
}

(async () => {
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  const normal = await browser.newContext({ viewport: { width: 390, height: 844 } });

  // sessionStorage is per tab, so the second visit has to be a reload of the
  // same page, not a fresh page in the same context.
  const page = await normal.newPage();
  await page.addInitScript(INIT);
  await page.goto(URL_UNDER_TEST, { waitUntil: "domcontentloaded" });
  const first = { label: "first visit", ...(await read(page)) };
  await page.reload({ waitUntil: "domcontentloaded" });
  const second = { label: "second visit (reload)", ...(await read(page)) };
  await page.close();

  const extras = await inspectExtras(normal);
  await normal.close();

  const reduced = await browser.newContext({
    viewport: { width: 390, height: 844 },
    reducedMotion: "reduce",
  });
  const quietPage = await reduced.newPage();
  await quietPage.addInitScript(INIT);
  await quietPage.goto(URL_UNDER_TEST, { waitUntil: "domcontentloaded" });
  const quiet = { label: "reduced motion", ...(await read(quietPage)) };
  await quietPage.close();
  await reduced.close();
  await browser.close();

  const checks = [
    ["first visit 6s", first.dwell >= 6100 && first.dwell <= 6900],
    ["second visit 3s", second.dwell >= 3100 && second.dwell <= 3900],
    ["reduced motion < 1s", quiet.dwell <= 1200],
    ["splash removed after close", first.gone && second.gone && quiet.gone],
    ["skip target 44x44", extras.skip_button?.width >= 44 && extras.skip_button?.height >= 44],
    ["no aria-valuenow", extras.visible.ariaValuenow === null],
    ["aria-valuetext present", Boolean(extras.visible.ariaValuetext)],
    ["no percent/step/skip word", !extras.visible.percent && !extras.visible.step && !extras.visible.wordSkip],
    ["manual close < 800ms", extras.manual_close_ms < 800],
  ];
  const timed = {
    first: { label: first.label, dwell_ms: first.dwell, splash_gone: first.gone },
    second: { label: second.label, dwell_ms: second.dwell, splash_gone: second.gone },
    quiet: { label: quiet.label, dwell_ms: quiet.dwell, splash_gone: quiet.gone },
  };

  console.log(
    JSON.stringify(
      { url: URL_UNDER_TEST, ...timed, extras, checks, ok: checks.every(([, pass]) => pass) },
      null,
      2
    )
  );
  if (!checks.every(([, pass]) => pass)) process.exit(1);
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
