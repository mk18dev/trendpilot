import { describe, expect, it } from "vitest";
import { cardHeading, renderToday } from "../../scripts/today-html.mjs";

const digest = {
  date: "2026-12-20",
  date_label: "۲۹ آذر ۱۴۰۵",
  stats: { citations: { with_quote: 2 } },
  topics: [
    { key: "a", fa: "جمینای هلیوم سریع‌تر شد", label: "Gemini Helium", platforms: ["x"], post_count: 2 },
  ],
  ideas: [
    {
      topic_key: "a",
      topic_fa: "جمینای هلیوم سریع‌تر شد",
      title: "",
      hook: "جمینای هلیوم استاندارد تازه‌ای برای سرعت تعریف می‌کند",
      source_quote: "Gemini Helium combines best-in-class intelligence with speed.",
      source_url: "https://x.com/example/status/1",
      source_platform: "x",
    },
    {
      topic_key: "a",
      topic_fa: "جمینای هلیوم سریع‌تر شد",
      title: "جمینای هلیوم سریع‌تر شد",
      hook: "سه ویژگی که هلیوم را برای بارهای سنگین متمایز می‌کند",
      source_quote: "Compared with Gemini Hydrogen, Helium delivers stronger performance.",
      source_url: "https://x.com/example/status/1",
      source_platform: "x",
    },
  ],
};

describe("cardHeading", () => {
  const topic = { fa: "جمینای هلیوم سریع‌تر شد", label: "Gemini Helium" };

  it("uses the hook as heading when the card title is empty or only repeats the topic", () => {
    expect(cardHeading({ hook: "قلاب کارت", title: "" }, topic)).toEqual({
      heading: "قلاب کارت",
      hook: "",
    });
    expect(cardHeading({ hook: "قلاب کارت", title: topic.fa }, topic)).toEqual({
      heading: "قلاب کارت",
      hook: "",
    });
  });

  it("uses a distinct card title as heading and the hook as supporting line", () => {
    expect(cardHeading({ hook: "قلاب کارت", title: "عنوان اختصاصی" }, topic)).toEqual({
      heading: "عنوان اختصاصی",
      hook: "قلاب کارت",
    });
  });
});

describe("renderToday", () => {
  it("never renders an empty card heading", () => {
    const html = renderToday(digest) ?? "";
    const headings = [...html.matchAll(/<h3[^>]*>([\s\S]*?)<\/h3>/g)].map((match) => match[1] ?? "");
    expect(headings).toHaveLength(2);
    expect(headings.every((text) => text.trim().length > 0)).toBe(true);
    expect(html).not.toContain("<h3></h3>");
  });

  it("renders every idea, its hook and its quote, not just the first four per topic", () => {
    const ideas = Array.from({ length: 7 }, (_, index) => ({
      ...digest.ideas[0],
      hook: `قلاب شماره ${index + 1} برای این موضوع`,
    }));
    const html = renderToday({ ...digest, ideas }) ?? "";
    expect(html.match(/<li>/g)).toHaveLength(7);
    for (let i = 1; i <= 7; i++) expect(html).toContain(`قلاب شماره ${i} برای این موضوع`);
    expect(html).toContain("Gemini Helium combines best-in-class intelligence with speed.");
  });
});
