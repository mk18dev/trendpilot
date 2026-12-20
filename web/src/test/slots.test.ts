import { describe, expect, it } from "vitest";
import { dropInvalidCards, dropLeftoverEngine, rewriteTargets } from "../../scripts/slots.mjs";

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

describe("dropLeftoverEngine", () => {
  const idea = (topic: string, source: string) => ({ topic_key: topic, source, hook: "یک قلاب فارسی که به اندازه کافی بلند است" });

  it("drops an engine card when its topic has a model-written one", () => {
    const digest = { ideas: [idea("a", "llm"), idea("a", "engine"), idea("b", "llm")] };
    expect(dropLeftoverEngine(digest, 1)).toBe(1);
    expect(digest.ideas.map((item) => item.source)).toEqual(["llm", "llm"]);
  });

  it("treats a card with no source as engine", () => {
    const digest = { ideas: [idea("a", "llm"), { topic_key: "a", hook: "یک قلاب فارسی که کافی بلند است" }] };
    expect(dropLeftoverEngine(digest, 1)).toBe(1);
    expect(digest.ideas).toHaveLength(1);
  });

  it("keeps engine cards on a topic that has nothing else", () => {
    const digest = { ideas: [idea("a", "llm"), idea("b", "engine")] };
    expect(dropLeftoverEngine(digest, 1)).toBe(0);
    expect(digest.ideas).toHaveLength(2);
  });

  it("never drops below the floor", () => {
    const digest = {
      ideas: [...Array.from({ length: 19 }, () => idea("a", "llm")), idea("a", "engine")],
    };
    expect(dropLeftoverEngine(digest, 20)).toBe(0);
    expect(digest.ideas).toHaveLength(20);
  });

  it("counts the floor against the whole digest, not one topic", () => {
    const digest = {
      ideas: [...Array.from({ length: 21 }, () => idea("a", "llm")), idea("a", "engine"), idea("a", "engine")],
    };
    expect(dropLeftoverEngine(digest, 20)).toBe(2);
    expect(digest.ideas).toHaveLength(21);
  });

  it("drops a template card when its topic already has a model-written card", () => {
    // 2026-12-19 still shipped one template: "اگر می‌خواهی از موج … این ۵ کار…".
    const digest = { ideas: [idea("a", "llm"), idea("a", "template"), idea("b", "llm")] };
    expect(dropLeftoverEngine(digest, 1)).toBe(1);
    expect(digest.ideas.map((item) => item.source)).toEqual(["llm", "llm"]);
  });

  it("keeps a template card on a topic that has nothing else", () => {
    const digest = { ideas: [idea("a", "llm"), idea("b", "template")] };
    expect(dropLeftoverEngine(digest, 1)).toBe(0);
    expect(digest.ideas).toHaveLength(2);
  });

  it("asks the model to rewrite a template slot too", () => {
    const targets = rewriteTargets(SLOTS, [card("x", "thread", "template", 4)], 4);
    expect(targets[0]).toEqual({ platform: "x", format: "thread", previousId: 4 });
  });
});

describe("dropInvalidCards", () => {
  const idea = (topic: string, id: number, hook: string) => ({ id, topic_key: topic, hook, source: "llm" });
  const topic = { key: "a", fa: "موضوع" };

  it("drops an invalid card while the topic keeps a valid one", () => {
    const digest = {
      topics: [topic],
      ideas: [
        idea("a", 1, "یک قلاب فارسی سالم برای این موضوع"),
        idea("a", 2, "قلاب خراب debat با واژه‌ی بی‌منبع"),
        idea("b", 3, "قلاب سالم دوم برای موضوع دیگر"),
      ],
    };
    expect(dropInvalidCards(digest, (item) => !item.hook.includes("debat"), 1)).toBe(1);
    expect(digest.ideas.map((item) => item.id)).toEqual([1, 3]);
  });

  it("keeps invalid cards when they are the only cards on their topic", () => {
    const digest = {
      topics: [topic],
      ideas: [idea("a", 2, "قلاب خراب debat با واژه‌ی بی‌منبع")],
    };
    expect(dropInvalidCards(digest, () => false, 1)).toBe(0);
    expect(digest.ideas).toHaveLength(1);
  });

  it("never drops below the floor", () => {
    const digest = {
      topics: [topic],
      ideas: [idea("a", 1, "سالم"), idea("a", 2, "خراب")],
    };
    expect(dropInvalidCards(digest, (item) => item.id === 1, 2)).toBe(0);
    expect(digest.ideas).toHaveLength(2);
  });
});
