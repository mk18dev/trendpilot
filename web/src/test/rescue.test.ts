import { describe, expect, it } from "vitest";
import { mergeRow, missingSlots, pickRow, usableHook } from "../../scripts/rescue.mjs";

const wanted = [
  { platform: "x", format: "thread" },
  { platform: "x", format: "contrarian" },
  { platform: "linkedin", format: "analysis" },
];

describe("usableHook", () => {
  it("accepts a Persian hook that reads like a post", () => {
    expect(usableHook("اگر مدل سه ماه دیگر همین‌جا بماند، چه چیزی را از دست می‌دهیم؟")).toBe(true);
  });

  it("rejects an English hook, because the digest is Persian", () => {
    expect(usableHook("An agent that grows with you is a promise, not a measurement")).toBe(false);
  });

  it("rejects a hook too short to be a first line", () => {
    expect(usableHook("عامل رشد")).toBe(false);
  });

  it("rejects leaked JSON or an object string", () => {
    expect(usableHook('{"hook":"عامل هوش مصنوعی که واقعاً با شما رشد می‌کند"}')).toBe(false);
    expect(usableHook("مقدار نامعتبر [object Object] برای این کارت")).toBe(false);
  });

  it("rejects a hook that talks about a placeholder heading", () => {
    expect(
      usableHook("اگر می‌خواهی از موج «موضوع داغ امروز · ۴» استفاده کنی، این کار را بکن")
    ).toBe(false);
  });

  it("rejects a hook that talks about its own headline", () => {
    expect(usableHook("در تیتر خبر آمده بود که مدل‌ها ارزان‌تر می‌شوند")).toBe(false);
  });

  it("rejects a hook that leaks another script", () => {
    expect(usableHook("تیم رده‌ی安全性 گوگل چک‌چرکر خود را شکست داد")).toBe(false);
    expect(usableHook("модель обещает быстрый ответ на همه پرسش‌ها")).toBe(false);
  });

  it("rejects template scaffolding even when it is Persian", () => {
    expect(
      usableHook("اگر می‌خواهی از موج «جنسن هوانگ» استفاده کنی، این ۵ کار را به ترتیب انجام بده:")
    ).toBe(false);
  });
});

describe("pickRow", () => {
  it("matches an answer row by its slot number", () => {
    const rows = [{ slot: 2, hook: "دوم" }, { slot: 1, hook: "اول" }];
    expect(pickRow(rows, 0).hook).toBe("اول");
    expect(pickRow(rows, 1).hook).toBe("دوم");
  });

  it("falls back to order when the model drops the slot field", () => {
    expect(pickRow([{ hook: "اول" }, { hook: "دوم" }], 1).hook).toBe("دوم");
  });

  it("returns an empty row instead of throwing on a missing answer", () => {
    expect(pickRow([], 3)).toEqual({});
    expect(pickRow(undefined, 0)).toEqual({});
  });
});

describe("missingSlots", () => {
  it("asks for every slot when the whole-topic answer was unusable", () => {
    expect(missingSlots(wanted, [])).toEqual([0, 1, 2]);
  });

  it("asks only for the slots the batch answer left empty", () => {
    const rows = [{ slot: 1, hook: "یک قلاب فارسی که واقعاً بلند و قابل استفاده است" }];
    expect(missingSlots(wanted, rows)).toEqual([1, 2]);
  });

  it("asks for a slot whose row is present but unusable", () => {
    const rows = [
      { slot: 1, hook: "یک قلاب فارسی که واقعاً بلند و قابل استفاده است" },
      { slot: 2, hook: "too short" },
      { slot: 3, hook: "یک قلاب فارسی دیگر که به اندازهٔ کافی بلند است" },
    ];
    expect(missingSlots(wanted, rows)).toEqual([1]);
  });
});

describe("mergeRow", () => {
  it("adds a single rescued row under its own slot number", () => {
    const merged = mergeRow([], 1, { hook: "یک قلاب فارسی که به اندازهٔ کافی بلند است" });
    expect(merged.length).toBe(1);
    expect(merged[0]?.slot).toBe(2);
  });

  it("replaces an unusable row in place instead of appending a duplicate", () => {
    const rows = [{ slot: 1, hook: "کوتاه" }, { slot: 2, hook: "too short" }];
    const merged = mergeRow(rows, 1, { hook: "یک قلاب فارسی که به اندازهٔ کافی بلند است" });
    expect(merged.length).toBe(2);
    expect(merged[1]?.hook).toBe("یک قلاب فارسی که به اندازهٔ کافی بلند است");
  });

  it("keeps slot numbers aligned so pickRow reads the rescued row", () => {
    const merged = mergeRow([], 2, { hook: "یک قلاب فارسی که به اندازهٔ کافی بلند است" });
    expect(pickRow(merged, 2).hook).toBe("یک قلاب فارسی که به اندازهٔ کافی بلند است");
  });
});
