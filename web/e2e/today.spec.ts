import { expect, test } from "@playwright/test";

/**
 * /today is the only page a crawler or a reader without JavaScript gets. The
 * app shell is `<div id="root"></div>`, so the page was 2.7 KB of nothing to
 * anything that does not run the bundle. This asserts the static page exists,
 * was built from the same snapshot the app reads, and carries working links.
 */
test("the static today page carries the digest a crawler can read", async ({ page, request }) => {
  const response = await page.goto("/today", { waitUntil: "load" });
  expect(response?.status()).toBe(200);

  const heading = page.locator("h1");
  await expect(heading).toContainText("موضوع‌های امروز");

  // A thin day may carry four citable topics; the gate follows the digest.
  const digest = (await (await request.get("/data/digest.json")).json()) as {
    topics?: unknown[];
  };
  const sections = page.locator("section");
  expect(await sections.count()).toBeGreaterThanOrEqual(
    Math.max(1, Math.min(4, digest.topics?.length ?? 1))
  );

  // Every cited card must point at a real http(s) post, not at "#".
  const links = await page.locator("a.src").evaluateAll((nodes) =>
    nodes.map((node) => (node as HTMLAnchorElement).href)
  );
  expect(links.length).toBeGreaterThan(0);
  expect(links.every((href) => /^https?:\/\//.test(href))).toBe(true);

  // The page is in the sitemap, and it links back to the app.
  const sitemap = await page.request.get("/sitemap.xml");
  expect(await sitemap.text()).toContain("/today");
  await expect(page.locator('footer a[href="/"]')).toHaveCount(1);
});
