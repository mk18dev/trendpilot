import { describe, expect, it } from "vitest";
import {
  hasForeignScript,
  normalizeDigits,
  numbersIn,
  unsourcedLatin,
  unsourcedNumbers,
} from "../../scripts/facts.mjs";

describe("normalizeDigits", () => {
  it("turns Persian digits into Latin ones", () => {
    expect(normalizeDigits("۲۰۲۷ و ۲.۳")).toBe("2027 و 2.3");
  });

  it("turns Arabic-Indic digits into Latin ones", () => {
    expect(normalizeDigits("٩٢٪")).toBe("92٪");
  });

  it("leaves Latin text alone", () => {
    expect(normalizeDigits("Qwen4-27B")).toBe("Qwen4-27B");
  });
});

describe("numbersIn", () => {
  it("finds every number in order", () => {
    expect(numbersIn("۲.۳ برابر سریع‌تر در ۲۰۲۷ با ۴ کانتکست")).toEqual(["2.3", "2027", "4"]);
  });

  it("returns nothing when there is no number", () => {
    expect(numbersIn("هیچ عددی این‌جا نیست")).toEqual([]);
  });
});

describe("unsourcedNumbers", () => {
  const evidence = ["Qwen4 35B runs 4-way HC on a 5090", "latency dropped in our test"];

  it("accepts a number the evidence contains", () => {
    expect(unsourcedNumbers("روی ۴-way HC با کارت ۵۰۹۰", evidence)).toEqual([]);
  });

  it("catches an invented figure", () => {
    expect(unsourcedNumbers("سرعت ۲.۳ برابر شد", evidence)).toEqual(["2.3"]);
  });

  it("catches a Persian-digit figure the source never gave", () => {
    expect(unsourcedNumbers("فیدلیتی ۹۲٪", evidence)).toEqual(["92"]);
  });

  it("does not treat a number split by punctuation as the same token", () => {
    expect(unsourcedNumbers("سال ۲۰۲۷", ["2027"])).toEqual([]);
    expect(unsourcedNumbers("سال ۲۰۲۸", ["2027"])).toEqual(["2028"]);
  });
});

describe("unsourcedLatin", () => {
  const evidence = [
    "Gemini Helium combines best-in-class intelligence",
    "Swarmholler searches Anna's Archive offline",
  ];

  it("accepts a product name the evidence mentions", () => {
    expect(unsourcedLatin("جمینای Helium استاندارد تازه‌ای برای بارهای سنگین است", evidence)).toEqual(
      []
    );
    expect(unsourcedLatin("Swarmholler ایندکس‌ها را روی دیسک محلی جستجو می‌کند", evidence)).toEqual(
      []
    );
  });

  it("rejects an English word the evidence never used", () => {
    expect(unsourcedLatin("پیش‌بینی: حملات debat چندعامله چک‌چکینگ را می‌شکند", evidence)).toEqual([
      "debat",
    ]);
    expect(unsourcedLatin("مدل تا سال depan وعده داده است", evidence)).toEqual(["depan"]);
  });

  it("matches whole tokens, so a real word cannot hide a garbled one", () => {
    expect(unsourcedLatin("این debat تازه است", ["debate about agents"])).toEqual(["debat"]);
  });
});

describe("hasForeignScript", () => {
  it("flags Chinese, Japanese, Korean and Cyrillic leaks", () => {
    expect(hasForeignScript("رده‌ی安全性 گوگل")).toBe(true);
    expect(hasForeignScript("привет модели")).toBe(true);
    expect(hasForeignScript("یک قلاب کاملاً فارسی برای کارت")).toBe(false);
  });
});
