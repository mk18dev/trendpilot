import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import digest from "../../public/data/digest.json";
import feeds from "../../public/data/feeds.json";
import health from "../../public/data/health.json";
import content from "../../public/data/content.json";
import { num, fa } from "../lib/format";
import { healthFor } from "../lib/data";
import { SOURCES } from "../lib/sources";

const feedFiles = import.meta.glob("../../public/data/feed/*.json", { eager: true }) as Record<
  string,
  { default: unknown }
>;

function apiTable(): Record<string, unknown> {
  const table: Record<string, unknown> = {
    "data/digest.json": digest,
    "data/feeds.json": feeds,
    "data/content.json": content,
    "data/health.json": health,
  };
  for (const [path, module] of Object.entries(feedFiles)) {
    const key = path.replace("../../public/", "");
    table[key] = module.default;
  }
  return table;
}

beforeEach(() => {
  const table = apiTable();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const key = String(input);
      const body = table[key];
      return {
        ok: body !== undefined,
        status: body === undefined ? 404 : 200,
        json: async () => body ?? {},
      } as Response;
    })
  );
  window.location.hash = "";
});

describe("app shell", () => {
  it("renders today's digest from the published snapshot", async () => {
    render(<App />);
    const items = num(digest.stats?.items_window ?? 0);
    expect((await screen.findAllByText(new RegExp(items))).length).toBeGreaterThan(0);
    const firstTopic = digest.topics?.[0]?.fa ?? digest.topics?.[0]?.label ?? "";
    expect((await screen.findAllByText(firstTopic)).length).toBeGreaterThan(0);
  });

  it("shows all five destinations in the dock", async () => {
    render(<App />);
    const nav = await screen.findByRole("navigation", { name: "منو" });
    expect(within(nav).getAllByRole("button")).toHaveLength(5);
  });

  it("navigates to the angles view through the dock", async () => {
    render(<App />);
    const nav = await screen.findByRole("navigation", { name: "منو" });
    fireEvent.click(within(nav).getByRole("button", { name: /زاویه‌ها/ }));
    await waitFor(() => expect(window.location.hash).toBe("#ideas"));
    await waitFor(
      () => expect(document.querySelectorAll(".angle-card").length).toBeGreaterThan(0),
      { timeout: 15000 }
    );
  });

  it("counts stale sources honestly in settings", async () => {
    window.location.hash = "#settings";
    render(<App />);
    const rows = Object.keys(SOURCES).map((key) => healthFor(digest, key));
    const healthy = rows.filter((row) => row.status === "healthy" && row.fresh !== false).length;
    const stale = rows.filter((row) => row.status === "healthy" && row.fresh === false).length;
    const expected = `${fa(healthy)} از ${fa(Object.keys(SOURCES).length)}${stale ? ` · ${fa(stale)} کهنه` : ""}`;
    const label = await screen.findByText("منابع سالم");
    const shown = (label.nextElementSibling?.textContent ?? "").replace(/\s+/g, " ").trim();
    expect(shown).toBe(expected.replace(/\s+/g, " ").trim());
  });

  it("opens a source and lists its posts", async () => {    render(<App />);
    const nav = await screen.findByRole("navigation", { name: "منو" });
    fireEvent.click(within(nav).getByRole("button", { name: /منابع/ }));
    await waitFor(() => expect(window.location.hash).toBe("#feeds"));
    const grid = await waitFor(() => {
      const node = document.querySelector(".feedgrid");
      if (!node) throw new Error("feed grid not rendered yet");
      return node as HTMLElement;
    });
    fireEvent.click(within(grid).getByRole("button", { name: /ایکس/ }));
    await waitFor(() => expect(window.location.hash).toBe("#feed/x"));
    expect((await screen.findAllByText("Paul Graham")).length).toBeGreaterThan(0);
  });

  it("links each mount card to a real topic source", async () => {
    window.location.hash = "#ideas";
    render(<App />);
    const cards = await waitFor(() => {
      const nodes = document.querySelectorAll<HTMLElement>(".idea-card");
      if (!nodes.length) throw new Error("no idea cards yet");
      return [...nodes];
    });
    // The view mounts twelve cards per group, so a topic's cards may not all be
    // in the DOM. Each mounted card still has to cite: its own source post
    // first, then the topic's other evidence, and never a link we invented.
    for (const card of cards) {
      const links = card.querySelectorAll("a.srclink");
      expect(links.length).toBeGreaterThan(0);
      expect(links.length).toBeLessThanOrEqual(4);
      expect(card.textContent).toContain("شاهد · اطمینان");
    }
    const evidenceUrls = new Set(
      (digest.topics ?? [])
        .flatMap((topic) => topic.evidence ?? [])
        .map((item) => item.url)
        .filter((url): url is string => Boolean(url))
    );
    for (const node of document.querySelectorAll<HTMLAnchorElement>(".idea-card a.srclink")) {
      expect(evidenceUrls.has(node.getAttribute("href") ?? "")).toBe(true);
      // A citation is a real post, not a label: it needs its own title and an
      // absolute URL. The old placeholder rendered text with no href at all,
      // and a body-text search for its words false-failed on model copy that
      // legitimately says "منبع خبر را با آژانس‌ها مقایسه کنید".
      expect((node.getAttribute("title") ?? "").trim().length).toBeGreaterThan(0);
      expect(node.getAttribute("href")).toMatch(/^https?:\/\//);
    }
  });
});
