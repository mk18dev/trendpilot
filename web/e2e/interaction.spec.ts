import { expect, test, type Page } from "@playwright/test";

async function open(page: Page, hash = "") {
  await page.addInitScript(() => sessionStorage.setItem("trendpilot-boot-seen", "1"));
  await page.goto(`/${hash}`, { waitUntil: "load" });
  await expect(page.locator(".dock")).toBeVisible();
}

test("a rating persists and can be taken back", async ({ page }) => {
  await open(page, "#ideas");
  const card = page.locator(".angle-card").first();
  await expect(card).toBeVisible();

  const up = card.getByRole("button", { name: "کاربردی" });
  const down = card.getByRole("button", { name: "ضعیف" });
  await expect(up).toHaveAttribute("aria-pressed", "false");

  await up.click();
  await expect(up).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".toast")).toContainText("کاربردی");

  // The second tap is the undo, not a second vote.
  await up.click();
  await expect(up).toHaveAttribute("aria-pressed", "false");
  await expect(page.locator(".toast")).toContainText("برداشته");

  await down.click();
  await expect(down).toHaveAttribute("aria-pressed", "true");

  // A reload must keep the vote: it lives in this browser, not the DOM.
  await page.reload({ waitUntil: "load" });
  const cardAfter = page.locator(".angle-card").first();
  await expect(cardAfter).toBeVisible();
  await expect(cardAfter.getByRole("button", { name: "ضعیف" })).toHaveAttribute(
    "aria-pressed",
    "true"
  );
});

test("the installed shell loads with the network off", async ({ page, context }) => {
  await open(page);
  await page.evaluate(async () => {
    await navigator.serviceWorker.ready;
  });
  // The first load registers the worker; a reload makes it control this page.
  await page.reload({ waitUntil: "load" });
  await expect
    .poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller)))
    .toBe(true);

  await context.setOffline(true);
  try {
    await page.reload({ waitUntil: "load" });
    await expect(page.locator(".dock")).toBeVisible();
    await expect(page.locator("main#view")).toContainText("امروز");
    await expect(page.locator(".ticker")).toBeVisible();
    await expect(page.locator(".srccard").first()).toBeVisible();
  } finally {
    await context.setOffline(false);
  }
});
