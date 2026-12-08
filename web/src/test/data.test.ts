import { describe, expect, it } from "vitest";
import {
  anglesFor,
  evidenceDepth,
  evidenceLinks,
  faTitle,
  freshLine,
  freshStats,
  healthFor,
  lateDigest,
  padAngles,
  statusOf,
} from "../lib/data";
import type { Digest, Topic } from "../lib/types";

const topic: Topic = {
  key: "abc",
  label: "Etsy sellers close shops",
  fa: "تعطیلی وسط فصل فروش",
  keywords: ["etsy", "sellers"],
  platforms: ["google_news", "reddit"],
  post_count: 2,
  score: 70,
  evidence: [{ platform: "reddit", author: "John", url: "https://example.com/a", title: "t" }],
};

const digest: Digest = {
  date: "2026-12-06",
  topics: [topic],
  ideas: [
    {
      id: 233,
      topic_key: "abc",
      platform: "x",
      format: "thread",
      hook: "قلاب",
      angle: "زاویه",
      why: "چرا",
    },
  ],
  sources: [
    { key: "x_public", status: "healthy", fresh: false, newest_age_hours: 50 },
    { key: "reddit", status: "healthy", fresh: true, newest_age_hours: 0.2 },
    { key: "linkedin_public", status: "blocked" },
  ],
  freshness: { sources: 2, fresh: 1, stale: 1, newest_age_hours: 0.2, oldest_age_hours: 50 },
};

describe("source health", () => {
  it("reads the real feed row behind a collector alias", () => {
    expect(healthFor(digest, "x").status).toBe("healthy");
    expect(healthFor(digest, "x").newest_age_hours).toBe(50);
  });

  it("says کهنه when a source answers but its newest post is days old", () => {
    expect(statusOf(digest, "x")).toEqual(["کهنه", "warn"]);
    expect(statusOf(digest, "reddit")).toEqual(["سالم", "ok"]);
    expect(statusOf(digest, "linkedin")).toEqual(["مسدود", "warn"]);
  });

  it("marks a source it has never seen as unknown", () => {
    expect(statusOf(digest, "youtube")).toEqual(["نامشخص", ""]);
  });
});

describe("angles", () => {
  it("uses the engine idea when no curated angle exists", () => {
    const list = anglesFor(digest, { topics: [] }, "abc");
    expect(list[0]?.hook).toBe("قلاب");
    expect(list[0]?.id).toBe(233);
    expect(list[0]?.stance).toBe("analytical");
  });

  it("prefers a hand-written angle matched on keywords", () => {
    const content = {
      topics: [
        {
          key: "other-key",
          fa: "عنوان دست‌نویس",
          keywords: ["etsy", "sellers"],
          angles: [{ hook: "قلاب دست‌نویس", angle: "متن", stance: "analytical" }],
        },
      ],
    };
    const list = anglesFor(digest, content, "abc");
    expect(list[0]?.hook).toBe("قلاب دست‌نویس");
    expect(list[0]?.id).toBe(233);
  });

  it("pads a short list with a personal angle instead of a hole", () => {
    const list = padAngles([{ hook: "one", stance: "analytical" }], topic, { topics: [] });
    expect(list).toHaveLength(2);
    expect(list[1]?.stance).toBe("personal");
    expect(list[1]?.hook).toContain("تجربه‌ی من");
  });

  it("names the topic in Persian, falling back to the English label", () => {
    expect(faTitle({ topics: [] }, topic)).toBe("تعطیلی وسط فصل فروش");
    expect(faTitle({ topics: [] }, { key: "z", label: "Only English" })).toBe("Only English");
  });
});

describe("freshness line", () => {
  it("counts fresh sources from the block when present", () => {
    const stats = freshStats(digest);
    expect(stats?.fresh).toBe(1);
    expect(stats?.sources).toBe(2);
  });

  it("derives the same numbers when an older digest has no block", () => {
    const older: Digest = { ...digest, freshness: undefined };
    const stats = freshStats(older);
    expect(stats?.sources).toBe(3);
    expect(stats?.fresh).toBe(1);
  });

  it("is not stale while half the sources are fresh", () => {
    expect(freshLine(freshStats(digest)).stale).toBe(false);
  });

  it("calls a one-day-old digest late only after the morning run", () => {
    expect(lateDigest(0, 0)).toBe(false);
    expect(lateDigest(1, 3)).toBe(false);
    expect(lateDigest(1, 9)).toBe(true);
    expect(lateDigest(2, 1)).toBe(true);
  });
});

describe("evidence depth", () => {
  it("counts the evidence behind a topic instead of guessing", () => {
    expect(evidenceDepth(topic)).toEqual({ count: 1, platforms: 1, confidence: "low" });
    expect(evidenceDepth(undefined)).toEqual({ count: 0, platforms: 0, confidence: "low" });
  });

  it("only calls it high with three sources on two platforms", () => {
    const three: Topic = {
      ...topic,
      evidence: [
        { platform: "reddit", url: "https://example.com/a" },
        { platform: "reddit", url: "https://example.com/b" },
        { platform: "reddit", url: "https://example.com/c" },
      ],
    };
    expect(evidenceDepth(three).confidence).toBe("medium");
    const mixed: Topic = {
      ...topic,
      evidence: [
        { platform: "reddit", url: "https://example.com/a" },
        { platform: "hn", url: "https://example.com/b" },
        { platform: "reddit", url: "https://example.com/c" },
      ],
    };
    expect(evidenceDepth(mixed)).toEqual({ count: 3, platforms: 2, confidence: "high" });
    expect(evidenceDepth({ ...topic, evidence: [] } as Topic).confidence).toBe("low");
  });

  it("links every evidence item that has a URL", () => {
    const list = evidenceLinks({
      ...topic,
      evidence: [
        { platform: "reddit", url: "https://example.com/a", title: "A" },
        { platform: "hn", title: "no url" },
        { platform: "x", url: "https://example.com/c" },
      ],
    });
    expect(list.map((item) => item.url)).toEqual([
      "https://example.com/a",
      "https://example.com/c",
    ]);
    expect(list[0]?.title).toBe("A");
    expect(list[1]?.title).toBe("منبع این موضوع");
  });
});
