import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { askModel, composeDirect } from "../lib/model";
import type { Health } from "../lib/types";

/**
 * The studio is the only path that leaves the browser, and until now not one
 * test touched it: `askModel` decided on its own how many times to retry, what
 * counted as retryable and when to give up, and a 402 could hang the panel for
 * half a minute with no assertion anywhere. These tests pin the contract the
 * UI relies on: bounded attempts, retry only on the statuses pollinations
 * actually returns, and a thrown error otherwise.
 */
const ok = (content: string) =>
  new Response(JSON.stringify({ choices: [{ message: { content } }] }), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });

describe("askModel", () => {
  const health: Health = { ok: true, llm: true, llm_config: { studio: true } };

  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("calls the public endpoint when health carries no base_url", async () => {
    const fetchMock = vi.fn(async () => ok("سلام"));
    vi.stubGlobal("fetch", fetchMock);

    await expect(askModel([{ role: "user", content: "hi" }], health)).resolves.toBe("سلام");
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const url = String((fetchMock.mock.calls[0] as unknown[])[0]);
    expect(url).toBe("https://text.pollinations.ai/v1/chat/completions");
  });

  it("honours an explicit base_url and trims the trailing slash", async () => {
    const fetchMock = vi.fn(async () => ok("ok"));
    vi.stubGlobal("fetch", fetchMock);

    await askModel([{ role: "user", content: "hi" }], {
      llm_config: { base_url: "https://example.test/v1/", model: "m" },
    });
    expect(String((fetchMock.mock.calls[0] as unknown[])[0])).toBe(
      "https://example.test/v1/chat/completions"
    );
    const body = JSON.parse(String((fetchMock.mock.calls[0] as unknown as [string, RequestInit])[1].body));
    expect(body.model).toBe("m");
  });

  it("retries a 429 and returns the second answer", async () => {
    let calls = 0;
    const fetchMock = vi.fn(async () => {
      calls += 1;
      return calls === 1 ? new Response("slow down", { status: 429 }) : ok("دوباره");
    });
    vi.stubGlobal("fetch", fetchMock);

    const promise = askModel([{ role: "user", content: "hi" }], health);
    await vi.advanceTimersByTimeAsync(4000);
    await expect(promise).resolves.toBe("دوباره");
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("gives up after three attempts on 402", async () => {
    const fetchMock = vi.fn(async () => new Response("payment required", { status: 402 }));
    vi.stubGlobal("fetch", fetchMock);

    const promise = askModel([{ role: "user", content: "hi" }], health);
    const assertion = expect(promise).rejects.toThrow("HTTP 402");
    await vi.advanceTimersByTimeAsync(4000);
    await vi.advanceTimersByTimeAsync(9000);
    await assertion;
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("does not retry a status the provider will not change (403)", async () => {
    const fetchMock = vi.fn(async () => new Response("forbidden", { status: 403 }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(askModel([{ role: "user", content: "hi" }], health)).rejects.toThrow("HTTP 403");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("surfaces an empty answer instead of returning a blank draft", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => ok("")));

    await expect(composeDirect({ topic: "t" } as never, health)).rejects.toThrow("empty answer");
  });
});
