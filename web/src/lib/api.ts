import type { Digest, Health, PerformanceRow, RatingRow } from "./types";

const CACHE_KEY = "radar-digest-v3";
const TR_KEY = "radar-translations-v1";
const RATE_KEY = "radar-ratings";
const PERF_KEY = "radar-performance";

/** Relative URLs keep one build working at "/" and under a sub-path. */
export async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const url = String(path).replace(/^\//, "");
  let last: Error = new Error("network");
  // A single failed request used to leave the shell on LOADING forever: the
  // loader has no retry, so a 0.7s edge hiccup was a blank app. Two retries with
  // a hard timeout turn that into a short wait.
  for (let attempt = 0; attempt < 3; attempt++) {
    if (attempt) await new Promise((resolve) => setTimeout(resolve, attempt * 700));
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 12000);
    try {
      const res = await fetch(url, {
        headers: { "Content-Type": "application/json" },
        ...init,
        signal: controller.signal,
      });
      let data: unknown = {};
      try {
        data = await res.json();
      } catch {
        data = {};
      }
      const payload = data as { ok?: boolean; error?: string };
      if (!res.ok || payload.ok === false) {
        last = new Error(payload.error || `HTTP ${res.status}`);
        // A 404 or a rejected payload will not fix itself in 700ms: stop here.
        // The old `throw` was caught by the block below and retried three times.
        if (res.status < 500) break;
        continue;
      }
      return data as T;
    } catch (error) {
      last = error instanceof Error ? error : new Error(String(error));
      if (last.name === "AbortError") last = new Error("timeout");
    } finally {
      clearTimeout(timer);
    }
  }
  throw last;
}

export function isStaticHost(health: Health | null): boolean {
  return Boolean(health?.run?.static);
}

export function cacheDigest(digest: Digest): void {
  try {
    localStorage.setItem(CACHE_KEY, JSON.stringify(digest));
  } catch {
    /* a full quota must not break the page */
  }
}

export function readCachedDigest(): Digest | null {
  try {
    const raw = localStorage.getItem(CACHE_KEY);
    return raw ? (JSON.parse(raw) as Digest) : null;
  } catch {
    return null;
  }
}

export const itemKey = (item: { url?: string; text?: string }): string =>
  String(item.url || "") + "#" + String(item.text || "").slice(0, 48);

export function readTranslationCache(): Record<string, string> {
  try {
    const value = JSON.parse(localStorage.getItem(TR_KEY) || "{}") as Record<string, unknown>;
    const out: Record<string, string> = {};
    for (const [key, row] of Object.entries(value)) {
      if (typeof row === "string") out[key] = row;
      else if (row && typeof row === "object" && typeof (row as { fa?: string }).fa === "string") {
        out[key] = (row as { fa: string }).fa;
      }
    }
    return out;
  } catch {
    return {};
  }
}

export function writeTranslationCache(key: string, value: string): void {
  const rows = readTranslationCache();
  rows[key] = value;
  try {
    localStorage.setItem(TR_KEY, JSON.stringify(rows));
  } catch {
    /* ignore quota */
  }
}

function readQueue<T>(key: string): Record<string, T> {
  try {
    const value = JSON.parse(localStorage.getItem(key) || "{}") as Record<string, T>;
    return value && typeof value === "object" ? value : {};
  } catch {
    return {};
  }
}

function writeQueue<T>(key: string, value: Record<string, T>): void {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* ignore quota */
  }
}

export function ratingKey(idea: {
  id?: number | null;
  idea_id?: number | null;
  topic_key?: string;
  format?: string;
}): string {
  // Readers pass an Idea (`id`), the writer passes a RatingRow (`idea_id`).
  // Using only `id` here saved every verdict under a topic key that nothing read.
  const id = idea.id ?? idea.idea_id;
  return id ? `i${id}` : `t:${idea.topic_key || ""}:${idea.format || ""}`;
}

export function ratingOf<T>(idea: {
  id?: number | null;
  idea_id?: number | null;
  topic_key?: string;
  format?: string;
}): T | null {
  return readQueue<T>(RATE_KEY)[ratingKey(idea)] ?? null;
}

export function saveRating(row: RatingRow, on: boolean): void {
  const rows = readQueue<RatingRow>(RATE_KEY);
  const key = ratingKey(row);
  if (on) rows[key] = row;
  else delete rows[key];
  writeQueue(RATE_KEY, rows);
}

export function savePerformance(row: PerformanceRow): void {
  const rows = readQueue<PerformanceRow>(PERF_KEY);
  rows[`p${row.posted_at}`] = row;
  writeQueue(PERF_KEY, rows);
}

export function feedbackCounts(): {
  ratings: RatingRow[];
  performance: PerformanceRow[];
} {
  return {
    ratings: Object.values(readQueue<RatingRow>(RATE_KEY)),
    performance: Object.values(readQueue<PerformanceRow>(PERF_KEY)),
  };
}

export function downloadFeedback(version: string): boolean {
  const { ratings, performance } = feedbackCounts();
  if (!ratings.length && !performance.length) return false;
  const payload = {
    exported_at: new Date().toISOString(),
    app: "radar-trendpilot",
    version,
    ratings,
    performance,
  };
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
  const anchor = document.createElement("a");
  anchor.href = URL.createObjectURL(blob);
  anchor.download = `radar-feedback-${new Date().toISOString().slice(0, 10)}.json`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(anchor.href), 4000);
  return true;
}
