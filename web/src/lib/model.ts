import { parseComposed, COMPOSE_SYSTEM, composePrompt, type ComposeBody } from "./compose";
import type { FeedItem, Health } from "./types";
import type { SourceMeta } from "./sources";

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/**
 * Keyless public endpoint: it rate-limits, and a busy anonymous queue can
 * answer 402/429. One bounded attempt, two slow retries, then the draft.
 *
 * The endpoint is a public constant in the bundle, not a secret; the published
 * health file stopped enumerating backend config, so the client falls back to
 * this when the snapshot does not carry one.
 */
const PUBLIC_ENDPOINT = "https://text.pollinations.ai/v1";

export async function askModel(
  messages: { role: string; content: string }[],
  health: Health | null
): Promise<string> {
  const conf = health?.llm_config ?? {};
  const base = String(conf.base_url || PUBLIC_ENDPOINT).replace(/\/$/, "");
  const url = `${base}/chat/completions`;
  const payload = JSON.stringify({
    model: conf.model || "openai",
    messages,
    stream: false,
    // Tells the provider which app is calling: the anonymous queue treats
    // identified requests better.
    referrer: window.location.origin,
  });
  let last: Error = new Error("model unavailable");
  for (let attempt = 0; attempt < 3; attempt++) {
    if (attempt) await sleep(attempt === 1 ? 4000 : 9000);
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 50000);
    try {
      const res = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: payload,
        signal: controller.signal,
      });
      if (!res.ok) {
        last = new Error(`HTTP ${res.status}`);
        if (![402, 429, 500, 502, 503, 504].includes(res.status)) throw last;
        continue;
      }
      const data = (await res.json()) as {
        choices?: { message?: { content?: string } }[];
      };
      return data.choices?.[0]?.message?.content || "";
    } catch (error) {
      last = error instanceof Error ? error : new Error(String(error));
      if (!/aborted|AbortError|Failed to fetch|NetworkError/i.test(String(last.message))) {
        throw last;
      }
    } finally {
      clearTimeout(timer);
    }
  }
  throw last;
}

export async function composeDirect(
  body: ComposeBody,
  health: Health | null
): Promise<{ text: string; source: "llm" }> {
  const raw = await askModel(
    [
      { role: "system", content: COMPOSE_SYSTEM },
      { role: "user", content: composePrompt(body) },
    ],
    health
  );
  const text = parseComposed(raw);
  if (!text) throw new Error("empty answer");
  return { text, source: "llm" };
}

export async function translateDirect(
  item: FeedItem,
  meta: SourceMeta,
  health: Health | null
): Promise<string> {
  const raw = await askModel(
    [
      {
        role: "system",
        content: "تو مترجم حرفه‌ای فناوری از انگلیسی به فارسی هستی. فقط JSON برمی‌گردانی.",
      },
      {
        role: "user",
        content:
          `این پست ${meta.en} را به فارسی روان برگردان. اسم برند، محصول و عدد را دست نزن.\n` +
          `لینک: ${String(item.url || "").trim()}\n\nمتن:\n${String(item.text || "")
            .replace(/\s+/g, " ")
            .trim()
            .slice(0, 1500)}\n\n` +
          'خروجی: {"fa":"ترجمه"}',
      },
    ],
    health
  );
  const text = parseComposed(raw, ["fa", "translation", "text"]);
  if (!text) throw new Error("empty answer");
  return text;
}
