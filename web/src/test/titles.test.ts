import { describe, expect, it } from "vitest";
import {
  applyTopicName,
  backfillTitles,
  cardTitle,
  needsName,
  usableTitle,
} from "../../scripts/titles.mjs";

describe("usableTitle", () => {
  const evidence = ["Qwen4 35B runs 4-way HC on a 5090", "the agent memory paper"];

  it("accepts a short Persian heading", () => {
    expect(usableTitle("علم جعلی، پایان ماجرا نیست")).toBe(true);
  });

  it("rejects an English heading", () => {
    expect(usableTitle("Jensen Huang's classified testimony")).toBe(false);
  });

  it("accepts a Persian heading that names a product in Latin letters", () => {
    expect(usableTitle("مدل Hojo-TTS-Light صدا را در لحظه می‌سازد")).toBe(true);
  });

  it("rejects a heading that is only a format label", () => {
    expect(usableTitle("تحلیل کوتاه")).toBe(false);
  });

  it("rejects a number the evidence does not contain", () => {
    expect(usableTitle("فیدلیتی ۹۲ درصدی در آزمون", evidence)).toBe(false);
  });

  it("accepts a number the evidence does contain", () => {
    expect(usableTitle("مدل ۳۵ میلیاردی روی ۵۰۹۰", evidence)).toBe(true);
  });

  it("rejects quotes inside the heading", () => {
    expect(usableTitle("«عاملی که با شما رشد می‌کند» چه می‌کند")).toBe(false);
  });
});

describe("needsName", () => {
  it("asks for a name when the heading is the numbered placeholder", () => {
    expect(needsName({ fa: "موضوع داغ امروز · ۱" })).toBe(true);
  });

  it("asks for a name when the heading is empty", () => {
    expect(needsName({ fa: "" })).toBe(true);
    expect(needsName(undefined)).toBe(true);
  });

  it("leaves a real heading alone", () => {
    expect(needsName({ fa: "علم جعلی، پایان ماجرا نیست" })).toBe(false);
  });
});

describe("applyTopicName", () => {
  const digest = () => ({
    topics: [
      { key: "a", fa: "موضوع داغ امروز · ۱" },
      { key: "b", fa: "یک نام دیگر" },
    ],
    ideas: [
      { topic_key: "a", topic_fa: "موضوع داغ امروز · ۱" },
      { topic_key: "a", topic_fa: "موضوع داغ امروز · ۱" },
      { topic_key: "b", topic_fa: "یک نام دیگر" },
    ],
  });

  it("writes the heading onto the topic and every card of it", () => {
    const d = digest();
    expect(applyTopicName(d, "a", "شهادت محرمانه، خشم علنی")).toBe(true);
    expect(d.topics[0]?.fa).toBe("شهادت محرمانه، خشم علنی");
    for (const idea of d.ideas) {
      if (idea.topic_key === "a") expect(idea.topic_fa).toBe("شهادت محرمانه، خشم علنی");
    }
    const other = d.ideas.find((idea) => idea.topic_key === "b");
    expect(other?.topic_fa).toBe("یک نام دیگر");
  });

  it("does nothing for an unknown topic", () => {
    expect(applyTopicName(digest(), "missing", "نام")).toBe(false);
  });
});

describe("cardTitle / backfillTitles", () => {
  it("fills empty card titles from the topic heading, not the English label", () => {
    const d = {
      topics: [{ key: "a", fa: "جمینای هلیوم سریع‌تر شد", label: "Gemini Helium ships" }],
      ideas: [
        { id: 1, topic_key: "a", title: "", topic_fa: "جمینای هلیوم سریع‌تر شد" },
        { id: 2, topic_key: "a", title: "عنوان اختصاصی کارت" },
      ],
    };
    expect(cardTitle(d.ideas[0], d.topics[0])).toBe("جمینای هلیوم سریع‌تر شد");
    expect(backfillTitles(d)).toBe(1);
    expect(d.ideas[0]?.title).toBe("جمینای هلیوم سریع‌تر شد");
    expect(d.ideas[1]?.title).toBe("عنوان اختصاصی کارت");
  });

  it("falls back to the topic label, never to an empty string when a title exists", () => {
    expect(cardTitle({}, { label: "Swarmholler" })).toBe("Swarmholler");
  });
});
