import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import axe from "axe-core";
import App from "../App";
import digest from "../../public/data/digest.json";
import feeds from "../../public/data/feeds.json";
import health from "../../public/data/health.json";
import content from "../../public/data/content.json";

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
    table[path.replace("../../public/", "")] = module.default;
  }
  return table;
}

// One gate per destination: a screen that ships with an axe violation fails CI.
const routes = ["", "#ideas", "#studio", "#settings"] as const;

describe("render screens without axe violations", () => {
  it.each(routes)("%s", async (route) => {
    const table = apiTable();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const body = table[String(input)];
        return {
          ok: body !== undefined,
          status: body === undefined ? 404 : 200,
          json: async () => body ?? {},
        } as Response;
      })
    );
    window.location.hash = route;
    const { container } = render(<App />);
    await screen.findAllByRole("main");
    await new Promise((resolve) => setTimeout(resolve, 400));
    const result = await axe.run(container, {
      // Contrast is measured in the browser against the real theme, not jsdom.
      rules: { "color-contrast": { enabled: false } },
    });
    const summary = result.violations.map((v) => `${v.id}: ${v.help}`).join(" | ");
    expect(summary).toBe("");
  }, 30000);
});
