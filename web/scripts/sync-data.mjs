/**
 * Pull the published digest snapshot into public/data before a build.
 *
 * The Vercel site is static: there is no Python server behind it, so the app
 * reads one frozen snapshot exactly like the GitHub Pages build does. Run this
 * whenever the pipeline has produced a newer digest.
 *
 *   node scripts/sync-data.mjs [base-url]
 */

import { mkdir, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";

const base = (process.argv[2] ?? "https://mk18dev.github.io/trendpilot/api").replace(/\/$/, "");
const out = join(process.cwd(), "public", "data");

async function save(url, target) {
  const response = await fetch(url, { headers: { "User-Agent": "trendpilot-web-sync" } });
  if (!response.ok) throw new Error(`${url} -> HTTP ${response.status}`);
  const body = await response.text();
  await mkdir(dirname(target), { recursive: true });
  await writeFile(target, body, "utf8");
  return body.length;
}

const digest = await fetch(`${base}/digest`);
if (!digest.ok) throw new Error(`digest -> HTTP ${digest.status}`);
const snapshot = await digest.json();

await mkdir(out, { recursive: true });
await writeFile(join(out, "digest.json"), JSON.stringify(snapshot), "utf8");

for (const name of ["feeds", "content", "health", "topics", "build"]) {
  try {
    await save(`${base}/${name}`, join(out, `${name}.json`));
  } catch (error) {
    console.warn(`skip ${name}: ${error.message}`);
  }
}

const feeds = JSON.parse(await save(`${base}/feeds`, join(out, "feeds.json")));
for (const row of feeds.feeds ?? []) {
  await save(`${base}/feed/${row.key}`, join(out, "feed", `${row.key}.json`));
}

console.log(
  `synced ${snapshot.topics?.length ?? 0} topics, ${feeds.feeds?.length ?? 0} feeds for ${snapshot.date}`
);
