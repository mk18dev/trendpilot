import { describe, expect, it } from "vitest";
import { capToQuotes } from "../../scripts/citations.mjs";

const cards = (topic: string, count: number) =>
  Array.from({ length: count }, (_, index) => ({ topic_key: topic, id: index }));

describe("one card per sentence", () => {
  it("caps a topic with a single sentence to a single card", () => {
    // 2026-12-14: topic 26bbbc shipped 13 cards that all quoted the same
    // sentence, so "every card is cited" was really "every topic is cited".
    expect(capToQuotes(cards("a", 13), new Map([["a", 1]]))).toHaveLength(1);
  });

  it("keeps the highest-ranked cards and never exceeds the pool", () => {
    const ranked = [0, 1, 2, 3, 4].map((id) => ({ topic_key: "a", id }));
    const kept = capToQuotes(ranked, new Map([["a", 3]]));
    expect(kept.map((idea) => (idea as { id: number }).id)).toEqual([0, 1, 2]);
  });

  it("counts each topic against its own pool", () => {
    const mixed = [...cards("a", 5), ...cards("b", 5)];
    const kept = capToQuotes(mixed, new Map([["a", 2], ["b", 4]]));
    expect(kept.filter((idea) => idea.topic_key === "a")).toHaveLength(2);
    expect(kept.filter((idea) => idea.topic_key === "b")).toHaveLength(4);
  });

  it("leaves a topic without a quotable pool untouched", () => {
    // A trend row has no sentence to cite. The digest gate drops such a topic;
    // this helper must not silently empty a demo that has no excerpts at all.
    const all = cards("a", 4);
    expect(capToQuotes(all, new Map())).toHaveLength(4);
  });
});
