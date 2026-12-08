import { describe, expect, it, vi } from "vitest";
import {
  cacheDigest,
  downloadFeedback,
  fetchJson,
  isStaticHost,
  itemKey,
  ratingKey,
  ratingOf,
  readCachedDigest,
  saveRating,
} from "../lib/api";
import type { Digest, RatingRow } from "../lib/types";

/** The loader only reads `ok`, `status` and `json()`. */
const reply = (body: unknown, status = 200) =>
  ({
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  }) as unknown as Response;

const row: RatingRow = {
  idea_id: 7,
  topic_key: "abc",
  platform: "x",
  format: "thread",
  verdict: 1,
  created_at: 1,
};

describe("fetchJson", () => {
  it("retries a 5xx and returns the body that follows", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(reply({ ok: false, error: "busy" }, 503))
      .mockResolvedValueOnce(reply({ ok: true, value: 7 }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(fetchJson<{ ok: boolean; value: number }>("data/x.json")).resolves.toEqual({
      ok: true,
      value: 7,
    });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("fails at once on a 4xx and keeps the server message", async () => {
    const fetchMock = vi.fn().mockResolvedValue(reply({ error: "not found" }, 404));
    vi.stubGlobal("fetch", fetchMock);

    await expect(fetchJson("data/missing.json")).rejects.toThrow("not found");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("treats ok:false on a 200 as an error", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(reply({ ok: false, error: "empty run" })));

    await expect(fetchJson("data/digest.json")).rejects.toThrow("empty run");
  });

  it("gives up after three attempts instead of loading forever", async () => {
    const fetchMock = vi.fn().mockResolvedValue(reply({ error: "down" }, 500));
    vi.stubGlobal("fetch", fetchMock);

    await expect(fetchJson("data/digest.json")).rejects.toThrow("down");
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("keeps going when a body is not JSON", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => {
          throw new SyntaxError("bad json");
        },
      } as unknown as Response)
    );

    await expect(fetchJson("data/feeds.json")).resolves.toEqual({});
  });
});

describe("digest cache", () => {
  it("round-trips a digest", () => {
    cacheDigest({ date: "2026-12-08" } as Digest);
    expect(readCachedDigest()).toEqual({ date: "2026-12-08" } as Digest);
  });

  it("does not throw when the quota is full", () => {
    const setItem = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("QuotaExceededError");
    });
    expect(() => cacheDigest({ date: "x" } as Digest)).not.toThrow();
    setItem.mockRestore();
  });

  it("returns null for a corrupt entry", () => {
    localStorage.setItem("radar-digest-v3", "{not json");
    expect(readCachedDigest()).toBeNull();
  });
});

describe("ratings", () => {
  it("saves and clears a verdict by idea id", () => {
    saveRating(row, true);
    expect(ratingKey(row)).toBe("i7");
    expect(ratingOf<RatingRow>(row)?.verdict).toBe(1);
    saveRating(row, false);
    expect(ratingOf<RatingRow>(row)).toBeNull();
  });

  it("falls back to topic and format when there is no id", () => {
    const bare = { ...row, idea_id: null };
    saveRating(bare, true);
    expect(ratingKey(bare)).toBe("t:abc:thread");
    expect(ratingOf<RatingRow>(bare)?.format).toBe("thread");
  });
});

describe("export and helpers", () => {
  it("refuses to export an empty feedback file", () => {
    expect(downloadFeedback("v1")).toBe(false);
  });

  it("builds a stable item key", () => {
    expect(itemKey({ url: "https://a.b/c", text: "hello" })).toBe("https://a.b/c#hello");
    expect(itemKey({})).toBe("#");
  });

  it("reads the static flag from health", () => {
    expect(isStaticHost({ run: { static: true } })).toBe(true);
    expect(isStaticHost({})).toBe(false);
    expect(isStaticHost(null)).toBe(false);
  });
});
