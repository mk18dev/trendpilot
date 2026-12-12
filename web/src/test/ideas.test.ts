import { describe, expect, it } from "vitest";
import digest from "../../public/data/digest.json";
import { categoryOf } from "../lib/taxonomy";
import { evidenceDepth } from "../lib/data";
import { familyOf, goalOf, playbookFor } from "../lib/playbook";
import { localDraft, limitsFor, trimToLimit, usableAnswer } from "../lib/compose";
import type { Digest, Topic } from "../lib/types";

const snapshot = digest as Digest;

describe("expanded idea set", () => {
  it("carries far more than three ideas per topic", () => {
    expect((snapshot.ideas ?? []).length).toBeGreaterThan(60);
    for (const topic of snapshot.topics ?? []) {
      const mine = (snapshot.ideas ?? []).filter((idea) => idea.topic_key === topic.key);
      expect(mine.length).toBeGreaterThanOrEqual(8);
    }
  });

  it("covers every publishing platform and at least six formats", () => {
    const platforms = new Set((snapshot.ideas ?? []).map((idea) => idea.platform));
    const formats = new Set((snapshot.ideas ?? []).map((idea) => idea.format));
    for (const platform of ["x", "linkedin", "instagram", "telegram"]) {
      expect(platforms.has(platform)).toBe(true);
    }
    expect(formats.size).toBeGreaterThanOrEqual(6);
  });

  it("never ships a non-Persian or empty hook", () => {
    for (const idea of snapshot.ideas ?? []) {
      const hook = String(idea.hook ?? "").trim();
      expect(hook.length).toBeGreaterThan(15);
      expect(/[\u0600-\u06FF]/.test(hook)).toBe(true);
      expect(hook).not.toMatch(/\{[^}]*\}|\[object/i);
    }
  });

  it("does not repeat a hook inside one topic", () => {
    for (const topic of snapshot.topics ?? []) {
      const hooks = (snapshot.ideas ?? [])
        .filter((idea) => idea.topic_key === topic.key)
        .map((idea) => String(idea.hook ?? "").trim());
      expect(new Set(hooks).size).toBe(hooks.length);
    }
  });
});

describe("citations", () => {
  it("lets a reader check each idea from the card itself", () => {
    const stats = (snapshot.stats as { citations?: Record<string, number> } | undefined)?.citations;
    if (!stats) return; // older snapshot, before the citation schema
    const evidence = new Map(
      (snapshot.topics ?? []).map((topic) => [
        topic.key,
        (topic.evidence ?? []).map((row) => String(row.excerpt ?? "").trim()).filter(Boolean),
      ])
    );
    const dates = new Map(
      (snapshot.topics ?? []).map((topic) => [
        topic.key,
        (topic.evidence ?? []).some((row) => Boolean(row.published_at)),
      ])
    );
    for (const idea of snapshot.ideas ?? []) {
      expect(idea.source_url, `${idea.id}`).toMatch(/^https?:\/\//);
      if (dates.get(idea.topic_key ?? "")) {
        expect(idea.source_published_at, `${idea.id}`).toBeTruthy();
      }
      const quote = String(idea.source_quote ?? "").trim();
      if (quote) {
        expect(quote.length).toBeGreaterThanOrEqual(40);
        const pool = (evidence.get(idea.topic_key ?? "") ?? []).join(" ");
        expect(pool).toContain(quote.slice(0, 60));
      }
    }
  });
});

describe("facet taxonomy", () => {
  it("classifies the snapshot topics into more than one category", () => {
    const keys = new Set((snapshot.topics ?? []).map((topic) => categoryOf(topic)));
    expect(keys.size).toBeGreaterThanOrEqual(3);
  });

  it("separates an AI story from a sports story", () => {
    const ai: Topic = { key: "a", label: "New LLM agents change the model race", keywords: ["llm"] };
    const sport: Topic = { key: "b", label: "spurs vs arsenal", keywords: ["spurs"] };
    expect(categoryOf(ai)).toBe("ai");
    expect(categoryOf(sport)).toBe("sport");
  });

  it("maps every covered format to a family and a goal", () => {
    for (const idea of snapshot.ideas ?? []) {
      expect(["analysis", "practical", "story", "visual"]).toContain(familyOf(idea.format));
      expect(["reach", "authority", "growth", "community"]).toContain(goalOf(idea.format));
      expect(playbookFor(idea.format).length).toBeGreaterThanOrEqual(3);
    }
  });

  it("labels every idea's confidence from the evidence it really has", () => {
    const byKey = new Map((snapshot.topics ?? []).map((topic) => [topic.key, topic]));
    for (const idea of snapshot.ideas ?? []) {
      const depth = evidenceDepth(byKey.get(idea.topic_key ?? ""));
      expect(
        idea.confidence,
        `${idea.topic_key}/${idea.platform}/${idea.format}`
      ).toBe(depth.confidence);
    }
  });
});

describe("studio guard rails", () => {
  it("rejects an English-only or tiny model answer", () => {
    expect(usableAnswer("This is just an English answer from a confused model.", 280)).toBe(false);
    expect(usableAnswer("کوتاه", 280)).toBe(false);
    expect(
      usableAnswer(
        "یک پاسخ فارسی واقعی که به اندازهٔ کافی بلند است و می‌تواند به عنوان متن پست استفاده شود.",
        280
      )
    ).toBe(true);
  });

  it("cuts a long answer on a sentence boundary", () => {
    const text = "جملهٔ اول کوتاه است. جملهٔ دوم کمی بلندتر است و ادامه دارد.";
    const cut = trimToLimit(text, 40);
    expect(cut.length).toBeLessThanOrEqual(41);
    expect(cut.endsWith("…") || /[.؟!]$/.test(cut)).toBe(true);
  });

  it("always returns a usable draft for every platform and length", () => {
    for (const platform of ["x", "linkedin", "instagram", "telegram"]) {
      for (const length of ["short", "mid", "long"]) {
        const text = localDraft({
          hook: "قلاب پست",
          angle: "نکتهٔ اول. نکتهٔ دوم. نکتهٔ سوم.",
          why: "چون حالا وقتش است",
          quote: "منبع واقعی",
          author: "نویسنده",
          source: "Reddit",
          url: "https://example.com/a",
          platform,
          length,
          tone: "analytic",
        });
        expect(text.length).toBeGreaterThan(30);
        expect(text).not.toMatch(/— \s*$/m);
        expect(limitsFor(platform, length)).toBeGreaterThan(200);
      }
    }
  });
});
