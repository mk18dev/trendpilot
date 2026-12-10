#!/usr/bin/env node
/**
 * Evidence stats for the published digest.
 *
 * The scorecard quotes counts (ideas, confidence, source, evidence depth). They
 * must come from the same file the app serves, not from a stale note, so this
 * prints them as JSON and can also check a claim:
 *
 *   node scripts/digest-stats.mjs
 *   node scripts/digest-stats.mjs https://trendpilot-eight.vercel.app/data/digest.json
 *   node scripts/digest-stats.mjs --expect-ideas 109
 */
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const LOCAL = path.join(HERE, "..", "public", "data", "digest.json");

const args = process.argv.slice(2);
const expectIndex = args.indexOf("--expect-ideas");
const expected = expectIndex >= 0 ? Number(args[expectIndex + 1]) : null;
const positional = args.filter(
  (value, i) => !value.startsWith("--") && (expectIndex < 0 || i !== expectIndex + 1)
);
const target = positional[0] ?? LOCAL;

const load = async () => {
  if (/^https?:/.test(target)) {
    const response = await fetch(target, { headers: { "cache-control": "no-cache" } });
    if (!response.ok) throw new Error(`${target} -> HTTP ${response.status}`);
    return response.json();
  }
  return JSON.parse(readFileSync(path.resolve(target), "utf8"));
};

const count = (rows, key) =>
  rows.reduce((out, row) => {
    const value = row[key] ?? "(missing)";
    out[value] = (out[value] ?? 0) + 1;
    return out;
  }, {});

const digest = await load();
const ideas = Array.isArray(digest.ideas) ? digest.ideas : (digest.topics ?? []).flatMap((t) => t.ideas ?? []);
const topics = digest.topics ?? [];
const evidence = topics.map((topic) => {
  const sources = Array.isArray(topic.sources) ? topic.sources : (topic.evidence ?? []);
  const platforms = [...new Set(sources.map((source) => source.platform).filter(Boolean))];
  return {
    key: topic.key,
    sources: sources.length,
    platforms: platforms.length,
    ideas: (topic.ideas ?? []).length,
  };
});

const hooks = ideas.map((idea) => (idea.hook ?? "").trim()).filter(Boolean);
const reasons = ideas.map((idea) => (idea.why ?? "").trim()).filter(Boolean);

const report = {
  source: target,
  date: digest.date ?? null,
  generated_at: digest.generated_at ?? null,
  ideas: ideas.length,
  topics: topics.length,
  confidence: count(ideas, "confidence"),
  idea_source: count(ideas, "source"),
  platforms: [...new Set(ideas.map((idea) => idea.platform).filter(Boolean))].length,
  formats: [...new Set(ideas.map((idea) => idea.format).filter(Boolean))].length,
  duplicate_hooks: hooks.length - new Set(hooks).size,
  duplicate_reasons: reasons.length - new Set(reasons).size,
  evidence_per_topic: evidence,
  single_source_topics: evidence.filter((row) => row.sources <= 1).length,
  two_platform_topics: evidence.filter((row) => row.platforms >= 2).length,
  three_source_two_platform_topics: evidence.filter((row) => row.sources >= 3 && row.platforms >= 2).length,
  ideas_without_source: ideas.filter((idea) => !idea.source).length,
};

console.log(JSON.stringify(report, null, 2));

if (expected !== null) {
  const ok = ideas.length === expected;
  console.log(`\nexpect-ideas ${expected}: ${ok ? "ok" : `FAIL (${ideas.length})`}`);
  if (!ok) process.exit(1);
}
