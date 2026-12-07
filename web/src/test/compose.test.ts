import { describe, expect, it } from "vitest";
import {
  cleanText,
  composePrompt,
  limitsFor,
  localDraft,
  parseComposed,
  type ComposeBody,
} from "../lib/compose";

const body: ComposeBody = {
  hook: "قلاب نهایی",
  angle: "جملهٔ اول. جملهٔ دوم. جملهٔ سوم.",
  why: "چون حالا وقتش است",
  quote: "Etsy sellers are closing shops",
  author: "John",
  source: "Reddit",
  url: "https://example.com/post",
  platform: "x",
  tone: "analytic",
  length: "short",
};

describe("structural draft", () => {
  it("writes an X thread with a separator and the source link", () => {
    const text = localDraft(body);
    expect(text.startsWith("قلاب نهایی")).toBe(true);
    expect(text).toContain("——");
    expect(text).toContain("https://example.com/post");
  });

  it("writes a LinkedIn post that credits the source", () => {
    const text = localDraft({ ...body, platform: "linkedin" });
    expect(text).toContain("منبع:");
    expect(text).toContain("John");
  });

  it("writes a numbered Instagram carousel", () => {
    const text = localDraft({ ...body, platform: "instagram", length: "long" });
    expect(text.split("\n")[0]).toContain("۱ —");
    expect(text).toContain("۲ —");
    expect(text).toContain("«Etsy sellers are closing shops»");
  });

  it("never leaves a numbered slide with an empty body", () => {
    const text = localDraft({ ...body, platform: "instagram", angle: "تک جمله" });
    expect(text).not.toMatch(/— \s*$/m);
  });

  it("collapses whitespace before drafting", () => {
    expect(cleanText("  a\n\n  b  ")).toBe("a b");
  });
});

describe("model answer parsing", () => {
  it("reads JSON inside a code fence", () => {
    expect(parseComposed('```json\n{"text":"متن نهایی"}\n```')).toBe("متن نهایی");
  });

  it("reads JSON surrounded by prose", () => {
    expect(parseComposed('حتماً! {"text":"متن"} — تمام')).toBe("متن");
  });

  it("keeps raw text when there is no JSON", () => {
    expect(parseComposed("فقط یک متن ساده")).toBe("فقط یک متن ساده");
  });

  it("accepts the alternate keys the model uses for translations", () => {
    expect(parseComposed('{"fa":"ترجمه"}', ["fa", "text"])).toBe("ترجمه");
  });
});

describe("compose prompt", () => {
  it("caps the quote and forbids invented facts", () => {
    const prompt = composePrompt({ ...body, quote: "x".repeat(900) });
    expect(prompt).toContain("x".repeat(600));
    expect(prompt).not.toContain("x".repeat(601));
    expect(prompt).toContain("هیچ عدد، تاریخ، نقل‌قول یا ادعای تازه‌ای");
  });

  it("names the destination platform and its ceiling", () => {
    const prompt = composePrompt({ ...body, platform: "linkedin" });
    expect(prompt).toContain("LinkedIn");
    expect(prompt).toContain("3000");
  });

  it("asks for a different variant when a seed is given", () => {
    expect(composePrompt({ ...body, seed: 2 })).toContain("با نسخه‌ی قبلی متفاوت باشد");
  });
});

describe("limits", () => {
  it("uses 280 for a short X post and 3000 for LinkedIn", () => {
    expect(limitsFor("x", "short")).toBe(280);
    expect(limitsFor("linkedin", "long")).toBe(3000);
    expect(limitsFor("unknown", "long")).toBe(3000);
  });
});
