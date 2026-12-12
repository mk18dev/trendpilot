import { describe, expect, it } from "vitest";
import { ago, avatar, count, fa, metricText, num, publishedLabel } from "../lib/format";

describe("persian number formatting", () => {
  it("converts latin digits and separators", () => {
    expect(fa("1,234")).toBe("۱٬۲۳۴");
    expect(fa(0)).toBe("۰");
    expect(fa(2026)).toBe("۲۰۲۶");
  });

  it("groups thousands before converting", () => {
    expect(num(2637)).toBe("۲٬۶۳۷");
    expect(num(null)).toBe("۰");
  });

  it("keeps compact counts readable", () => {
    expect(count(940)).toBe("۹۴۰");
    expect(count(12_400)).toBe("۱۲ هزار");
    expect(count(2_500_000)).toBe("۲٫۵ میلیون");
  });
});

describe("time labels", () => {
  it("never claims a future post", () => {
    expect(ago(0)).toBe("همین حالا");
    expect(ago(3.4)).toBe("۳ ساعت پیش");
    expect(ago(24)).toBe("دیروز");
    expect(ago(72)).toBe("۳ روز پیش");
  });

  it("renders a citation date, or nothing at all", () => {
    const label = publishedLabel("2026-12-11T06:30:00+00:00");
    expect(label).not.toBe("");
    expect(label).not.toBe("Invalid Date");
    expect(publishedLabel("")).toBe("");
    expect(publishedLabel("not-a-date")).toBe("");
    expect(publishedLabel(undefined)).toBe("");
  });
});

describe("engagement text", () => {
  it("names the metric the platform reports", () => {
    expect(metricText({ views: 93_355 })).toBe("بازدید ۹۳ هزار");
    expect(metricText({ likes: 603 })).toBe("لایک ۶۰۳");
    expect(metricText({ stars: 1200 })).toBe("ستاره ۱٫۲ هزار");
    expect(metricText({})).toBe("");
    expect(metricText(null)).toBe("");
  });
});

describe("avatars", () => {
  it("takes two initials when a name has two words", () => {
    expect(avatar("Paul Graham")).toBe("PG");
  });

  it("falls back to the first two letters of a single word", () => {
    expect(avatar("Reddit")).toBe("RE");
    expect(avatar("")).toBe("");
  });
});
