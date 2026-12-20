import { expect, test, type Page } from "@playwright/test";

/** Skip the splash; these specs are about the shell, not the intro. */
async function open(page: Page, hash = "") {
  await page.addInitScript(() => sessionStorage.setItem("trendpilot-boot-seen", "1"));
  await page.goto(`/${hash}`, { waitUntil: "load" });
  await expect(page.locator(".dock")).toBeVisible();
}

/** The splash owns the first tab stop while it is up; dismiss it first. */
async function dismissSplash(page: Page) {
  const skip = page.getByTestId("boot-skip");
  if (await skip.isVisible().catch(() => false)) await skip.click();
  await expect(page.getByTestId("boot-splash")).toHaveCount(0);
}

async function axeViolations(page: Page) {
  await page.addScriptTag({ url: "/axe.min.js" });
  // Let reveal animations finish: axe reads computed opacity, and a card caught
  // mid-fade has a blended background that reports a false color-contrast hit.
  await page.waitForTimeout(700);
  return page.evaluate(async () => {
    const result = await (
      window as unknown as {
        axe: {
          run: (ctx: Document, opts: unknown) => Promise<{
            violations: {
              id: string;
              nodes: { target: unknown[]; html: string; failureSummary?: string }[];
            }[];
          }>;
        };
      }
    ).axe.run(document, {
      runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] },
    });
    return result.violations.map((violation) => ({
      id: violation.id,
      nodes: violation.nodes.map((node) => ({
        target: node.target,
        html: node.html.slice(0, 180),
        summary: (node.failureSummary ?? "").slice(0, 240),
      })),
    }));
  });
}

test("dock has five destinations and reaches the angle view", async ({ page }) => {
  await open(page);
  const dock = page.getByRole("navigation", { name: "منو" });
  await expect(dock.getByRole("button")).toHaveCount(5);

  await dock.getByRole("button", { name: "زاویه‌ها", exact: true }).click();
  await expect(page).toHaveURL(/#ideas$/);
  await expect(page.locator(".angle-card").first()).toBeVisible();
});

test("the angle view mounts a chunk and every card cites a real post", async ({ page, request }) => {
  // The first paint is twelve cards per platform group, so the number of cards
  // depends on the digest, not on the app: a run that drops a thin topic shows
  // fewer groups. Hard-coding 48/4 failed the moment the pipeline started
  // refusing a topic whose only evidence was a Google Trends row.
  type Digest = {
    ideas: { platform?: string; source_url?: string }[];
    stats?: { citations?: { with_url?: number } };
  };
  const digest = (await (await request.get("/data/digest.json")).json()) as Digest;
  const perGroup = new Map<string, number>();
  for (const idea of digest.ideas) {
    const key = idea.platform ?? "";
    perGroup.set(key, (perGroup.get(key) ?? 0) + 1);
  }
  const sizes = [...perGroup.values()];
  const expectedFirst = sizes.reduce((sum, size) => sum + Math.min(12, size), 0);
  const expectedMore = sizes.filter((size) => size > 12).length;

  await open(page, "#ideas");
  const cards = page.locator(".angle-card");
  await expect(cards.first()).toBeVisible();

  const first = await cards.count();
  expect(first).toBe(expectedFirst);
  expect(await page.locator("button.more-cards").count()).toBe(expectedMore);

  const hrefs = await page
    .locator(".angle-card a.srclink")
    .evaluateAll((nodes) => nodes.map((node) => node.getAttribute("href") ?? ""));
  expect(hrefs.length).toBeGreaterThan(0);
  expect(hrefs.every((href) => href.startsWith("http"))).toBe(true);

  const own = await page
    .locator(".angle-card a.srclink")
    .evaluateAll((nodes) =>
      nodes.filter((node) => (node.textContent ?? "").includes("منبع این ایده")).length
    );
  // A card labels its first link "منبع این ایده" only when the idea carries its
  // own URL. When the digest publishes one for every idea, every rendered card
  // must have it; a run that ships a card without one is a real gap, not a test
  // bug, so it fails here as a missing own-link rather than as a count mismatch.
  if (digest.stats?.citations?.with_url === digest.ideas.length) {
    expect(own).toBe(first);
  } else {
    expect(own).toBeGreaterThan(0);
  }

  if (expectedMore > 0) {
    await page.locator("button.more-cards").first().click();
    await expect.poll(async () => cards.count()).toBeGreaterThan(first);
  } else {
    // A thin day may have eight cards, none in a group above twelve.
    await expect(page.locator("button.more-cards")).toHaveCount(0);
  }

  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth
  );
  expect(overflow).toBe(0);
});

test("a card carries the quoted sentence and date of its source", async ({ page }) => {
  await open(page, "#ideas");
  const quote = page.locator(".citation blockquote").first();
  await quote.scrollIntoViewIfNeeded();
  await expect(quote).toBeVisible();
  // textContent, not innerText: cards use content-visibility:auto, so an
  // off-screen card has no rendered text until it scrolls in.
  const sentence = ((await quote.textContent()) || "").trim();
  expect(sentence.length).toBeGreaterThan(30);

  const figure = page.locator(".citation").first();
  await expect(figure.locator("figcaption a")).toHaveAttribute("href", /^https?:\/\/\S+$/);
  const stamp = ((await figure.locator("figcaption span").textContent()) || "").trim();
  expect(stamp.length).toBeGreaterThan(0);
});

test("studio opens with a composed draft", async ({ page }) => {
  await open(page, "#studio");
  const draft = page.locator("textarea.outtext");
  await expect(draft).toBeVisible();
  const text = await draft.inputValue();
  expect(text.length).toBeGreaterThan(20);
});

test("settings reports source health", async ({ page }) => {
  await open(page, "#settings");
  await expect(page.locator("main#view")).toContainText("منابع سالم");
  await expect(page.locator("main#view a[href='./report']")).toBeVisible();
});

test("keyboard: skip link is the first stop and lands on the view", async ({ page }) => {
  await open(page);
  await dismissSplash(page);
  await page.keyboard.press("Tab");
  const first = await page.evaluate(() => ({
    className: document.activeElement?.className ?? "",
    text: document.activeElement?.textContent ?? "",
  }));
  expect(first.className).toContain("skip-link");
  expect(first.text).toContain("پرش به محتوا");

  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/#view$/);
  const focus = await page.evaluate(() => document.activeElement?.id ?? "");
  expect(focus).toBe("view");
});

for (const width of [360, 390]) {
  test(`axe finds nothing on the angle view at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    await open(page, "#ideas");
    await expect(page.locator(".angle-card").first()).toBeVisible();
    expect(await axeViolations(page)).toEqual([]);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth
      )
    ).toBe(0);
  });
}
