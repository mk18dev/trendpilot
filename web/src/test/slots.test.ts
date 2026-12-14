import { describe, expect, it } from "vitest";
import { rewriteTargets } from "../../scripts/slots.mjs";

const SLOTS: Array<[string, string]> = [
  ["x", "thread"],
  ["x", "contrarian"],
  ["linkedin", "analysis"],
  ["instagram", "carousel"],
];

const card = (platform: string, format: string, source: string, id: number) => ({
  id,
  platform,
  format,
  hook: `قلاب ${id}`,
  source,
});

describe("which slots the model must write", () => {
  it("asks for an engine slot again so the model can rewrite it", () => {
    // 2026-12-14: 15 of 32 cards were engine templates the model never saw.
    const targets = rewriteTargets(SLOTS, [card("x", "thread", "engine", 7)], 4);
    expect(targets[0]).toEqual({ platform: "x", format: "thread", previousId: 7 });
  });

  it("does not pay the model for a slot it already wrote", () => {
    const targets = rewriteTargets(SLOTS, [card("x", "thread", "llm", 7)], 4);
    expect(targets.map((t) => `${t.platform}|${t.format}`)).not.toContain("x|thread");
  });

  it("never asks for more cards than the sentence pool can cite", () => {
    const targets = rewriteTargets(SLOTS, [], 2);
    expect(targets).toHaveLength(2);
  });

  it("keeps a one-sentence topic at one card", () => {
    const targets = rewriteTargets(SLOTS, [card("x", "contrarian", "engine", 3)], 1);
    expect(targets).toHaveLength(1);
  });

  it("counts a card without a source as engine, because the digest does", () => {
    // The published engine digest has no `source` on its cards; backfillCitations
    // labels them engine afterwards. The first version of this helper read that
    // as "already model-written" and rewritten nothing.
    const bare = { id: 9, platform: "x", format: "thread", hook: "قلاب نه" };
    const targets = rewriteTargets(SLOTS, [bare], 4);
    expect(targets[0]).toEqual({ platform: "x", format: "thread", previousId: 9 });
  });

  it("rewrites an engine slot the canonical list does not know", () => {
    const odd = card("linkedin", "contrarian", "engine", 4);
    const targets = rewriteTargets(SLOTS, [odd], 4);
    expect(targets[0]).toEqual({ platform: "linkedin", format: "contrarian", previousId: 4 });
  });

  it("leaves room for the model cards already kept", () => {
    const kept = [card("x", "thread", "llm", 1), card("linkedin", "analysis", "llm", 2)];
    const targets = rewriteTargets(SLOTS, kept, 3);
    expect(targets).toHaveLength(1);
  });
});
