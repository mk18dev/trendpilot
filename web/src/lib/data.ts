import { ALIAS, SOURCES, STATUS, STATUS_ORDER } from "./sources";
import { fa } from "./format";
import type {
  Angle,
  Content,
  CuratedTopic,
  Digest,
  Freshness,
  SourceRow,
  Topic,
} from "./types";

export interface HealthRow extends Partial<SourceRow> {
  status: string;
}

/** The alias row is the real feed; the plain key is the collector group. */
export function healthFor(digest: Digest, key: string): HealthRow {
  const names = [key, ALIAS[key]].filter((value): value is string => Boolean(value));
  const rows = names
    .map((name) => (digest.sources || []).find((source) => source.key === name))
    .filter((row): row is SourceRow => Boolean(row))
    .sort((a, b) => STATUS_ORDER.indexOf(a.status) - STATUS_ORDER.indexOf(b.status));
  return rows[0] ?? { status: "unknown" };
}

/**
 * A feed can answer 200 while its newest post is months old. Say "کهنه"
 * instead of "سالم" when freshness is known and bad.
 */
export function statusOf(digest: Digest, key: string): [string, string] {
  const row = healthFor(digest, key);
  if (row.status === "healthy" && row.fresh === false) return ["کهنه", "warn"];
  return STATUS[row.status] ?? [row.status, ""];
}

export function topicByKey(digest: Digest, key: string | null | undefined): Topic | null {
  if (!key) return null;
  return (digest.topics || []).find((topic) => topic.key === key) ?? null;
}

/**
 * The hand-written angles are joined against one digest. A re-keyed topic still
 * describes the same story, so keywords decide when the key moved.
 */
export function curatedFor(content: Content, topic: Topic | null): CuratedTopic | null {
  if (!topic) return null;
  const list = content.topics || [];
  const exact =
    list.find((row) => row.key === topic.key) ??
    list.find((row) => Boolean(row.label) && row.label === topic.label);
  if (exact) return exact;
  const words = new Set((topic.keywords || []).map((word) => String(word).toLowerCase()));
  if (!words.size) return null;
  let best: CuratedTopic | null = null;
  let bestScore = 0;
  for (const candidate of list) {
    const other = new Set((candidate.keywords || []).map((word) => String(word).toLowerCase()));
    if (!other.size) continue;
    const shared = [...words].filter((word) => other.has(word)).length;
    const score = shared / Math.max(1, Math.min(words.size, other.size));
    if (shared >= 2 && score > bestScore) {
      best = candidate;
      bestScore = score;
    }
  }
  return bestScore >= 0.5 ? best : null;
}

export function faTitle(content: Content, topic: Topic | null | undefined): string {
  if (!topic) return "";
  const curated = curatedFor(content, topic);
  return (curated && curated.fa) || topic.fa || topic.label || "";
}

export function anglesFor(
  digest: Digest,
  content: Content,
  topicKey: string | null | undefined
): Angle[] {
  const topic = topicByKey(digest, topicKey);
  const curated = curatedFor(content, topic || null);
  const digestIdeas = (digest.ideas || []).filter((idea) => idea.topic_key === topicKey);
  let list: Angle[];
  if (curated?.angles?.length) {
    // A curated angle has no database id; pair it with the engine idea at the
    // same position so a thumb can point at a real row.
    list = curated.angles.map((angle, index) => ({
      ...angle,
      id: digestIdeas[index]?.id ?? null,
    }));
  } else {
    const stances = ["analytical", "practical", "personal"];
    const heat = topic ? Math.max(30, Math.round(topic.score || 0)) : 50;
    list = digestIdeas.map((row, index) => ({
      id: row.id ?? null,
      hook: row.hook,
      angle: row.angle,
      why_now: row.why,
      platform: row.platform,
      format: row.format,
      stance: stances[index % stances.length],
      heat,
    }));
  }
  return padAngles(list, topic, content);
}

/** The screen says "three angles"; a run that produced two must not show a hole. */
export function padAngles(list: Angle[], topic: Topic | null, content: Content): Angle[] {
  const out = [...list];
  const has = (stance: string) => out.some((angle) => angle.stance === stance);
  if (!has("personal") && out.length < 3) {
    const title = topic ? faTitle(content, topic) : "";
    out.push({
      id: null,
      hook: topic ? `تجربه‌ی من با «${title}»: یک تصمیم و هزینه‌اش` : "تجربه‌ی من",
      angle:
        "از زاویهٔ شخصی بنویس: چه تصمیمی گرفتی، چه چیزی از دست دادی و اگر برگردی چه می‌کنی. یک عدد و یک پیامد کافی است.",
      why_now: "روایت شخصی با هزینهٔ واقعی، در هر سه پلتفرم بهتر از تحلیل خشک دیده می‌شود.",
      platform: out[0]?.platform || "x",
      format: "story",
      stance: "personal",
      heat: out[0]?.heat || 40,
    });
  }
  return out;
}

export function prettyHook(
  digest: Digest,
  content: Content,
  topic: Topic | null | undefined,
  fallback: string
): string {
  const list = anglesFor(digest, content, topic?.key);
  return list[0]?.hook ?? fallback;
}

/** One honest sentence about how old the corpus is; older digests lack the block. */
export function freshStats(digest: Digest): Freshness | null {
  const block = digest.freshness;
  if (block && block.sources !== undefined) return block;
  const rows = digest.sources || [];
  if (!rows.length) return null;
  const ages = rows
    .map((row) => row.newest_age_hours)
    .filter((value): value is number => value !== null && value !== undefined);
  return {
    sources: rows.length,
    fresh: rows.filter((row) => row.fresh).length,
    stale: rows.filter((row) => !row.fresh).length,
    degraded: rows.filter((row) => row.status === "degraded").length,
    blocked: rows.filter((row) => row.status === "blocked").length,
    newest_age_hours: ages.length ? Math.min(...ages) : null,
    oldest_age_hours: ages.length ? Math.max(...ages) : null,
  };
}

export function freshLine(freshness: Freshness | null): {
  text: string;
  stale: boolean;
} {
  if (!freshness) return { text: "", stale: false };
  const newest = freshness.newest_age_hours;
  const oldest = freshness.oldest_age_hours;
  const newestText =
    newest === null || newest === undefined
      ? ""
      : newest < 1
        ? "تازه‌ترین پست کمتر از یک ساعت پیش"
        : `تازه‌ترین پست ${fa(Math.round(newest))} ساعت پیش`;
  const oldestText =
    oldest === null || oldest === undefined || oldest < 24
      ? ""
      : `قدیمی‌ترین ${fa(Math.round(oldest / 24))} روز`;
  const theCount = `${fa(freshness.fresh || 0)} از ${fa(freshness.sources || 0)} منبع تازه`;
  const bits = [theCount, newestText, oldestText].filter(Boolean);
  const stale = (freshness.fresh || 0) < (freshness.sources || 0) / 2;
  return { text: bits.join(" · "), stale };
}

export function digestAgeDays(digest: Digest | null): number {
  const iso = digest?.date;
  if (!iso) return 0;
  const parts = String(iso).split("-").map(Number);
  if (parts.length !== 3 || parts.some((n) => !Number.isFinite(n))) return 0;
  const [year, month, day] = parts as [number, number, number];
  // Compare calendar dates: the digest is published for the reader's day.
  const then = Date.UTC(year, month - 1, day);
  const today = new Date();
  const now = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate());
  return Math.max(0, Math.floor((now - then) / 86400000));
}

/**
 * One day behind is normal until the morning run has had time to publish;
 * calling that "late" at 00:05 alarms the reader every midnight.
 */
export function lateDigest(ageDays: number, hour = new Date().getHours()): boolean {
  return ageDays >= 2 || (ageDays === 1 && hour >= 9);
}

export function sourceLabel(key: string): string {
  return SOURCES[key]?.fa ?? key;
}

/**
 * Confidence is a claim about the evidence, so it is counted, not typed in by
 * hand. Every idea used to carry "medium" because that was the default string,
 * which told the reader nothing. Three independent sources on two platforms is
 * the only case that earns "high"; one source is honestly "low".
 */
export function evidenceDepth(topic: Topic | null | undefined): {
  count: number;
  platforms: number;
  confidence: "low" | "medium" | "high";
} {
  const items = (topic?.evidence ?? []).filter((item) => Boolean(item));
  const platforms = new Set(items.map((item) => item.platform).filter(Boolean)).size;
  const confidence =
    items.length >= 3 && platforms >= 2 ? "high" : items.length >= 2 ? "medium" : "low";
  return { count: items.length, platforms, confidence };
}

export const CONFIDENCE_FA: Record<string, string> = {
  high: "بالا",
  medium: "متوسط",
  low: "کم",
};

/** Every evidence item with a link, so a card is not limited to the first one. */
export function evidenceLinks(
  topic: Topic | null | undefined
): Array<{ url: string; title: string; platform: string; label: string }> {
  return (topic?.evidence ?? [])
    .filter((item): item is typeof item & { url: string } => Boolean(item?.url))
    .map((item) => ({
      url: item.url,
      title: item.title || "منبع این موضوع",
      platform: item.platform,
      label: sourceLabel(item.platform),
    }));
}
