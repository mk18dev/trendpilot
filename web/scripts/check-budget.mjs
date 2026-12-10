#!/usr/bin/env node
/**
 * Bundle budget gate.
 *
 * The app is judged on a phone: the first route a visitor opens should stay
 * under 75KB gzip of JavaScript and 12KB gzip of CSS. Lazy destination chunks
 * get their own, smaller ceiling. The numbers are deliberately a few KB above
 * today's build so a real regression fails and a normal refactor does not.
 */
import { readFileSync, readdirSync, existsSync } from "node:fs";
import { gzipSync } from "node:zlib";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const DIST = path.join(HERE, "..", "dist");

// Decimal kB, the same unit Vite prints, so the gate and the build log agree.
const LIMITS = {
  entryJs: 75_000,
  entryCss: 12_000,
  lazyChunk: 12_000,
  totalJs: 110_000,
};

if (!existsSync(DIST)) {
  console.error("budget: dist/ is missing; run npm run build first");
  process.exit(1);
}

const assetsDir = path.join(DIST, "assets");
const files = readdirSync(assetsDir).filter((name) => /\.(js|css)$/.test(name));
if (!files.length) {
  console.error("budget: no hashed assets found in dist/assets");
  process.exit(1);
}

const rows = files
  .map((name) => {
    const raw = readFileSync(path.join(assetsDir, name));
    return {
      name,
      kind: name.endsWith(".js") ? "js" : "css",
      raw: raw.length,
      gzip: gzipSync(raw, { level: 9 }).length,
      lazy: !name.startsWith("index-"),
    };
  })
  .sort((a, b) => b.gzip - a.gzip);

const entry = rows.filter((row) => !row.lazy);
const lazy = rows.filter((row) => row.lazy);
const entryJs = entry.filter((row) => row.kind === "js").reduce((sum, row) => sum + row.gzip, 0);
const entryCss = entry.filter((row) => row.kind === "css").reduce((sum, row) => sum + row.gzip, 0);
const totalJs = rows.filter((row) => row.kind === "js").reduce((sum, row) => sum + row.gzip, 0);

const kb = (bytes) => `${(bytes / 1000).toFixed(2)}KB`;
const failures = [];

for (const row of rows) {
  const limit = row.lazy ? LIMITS.lazyChunk : row.kind === "js" ? LIMITS.entryJs : LIMITS.entryCss;
  if (row.gzip > limit) {
    failures.push(`${row.name}: ${kb(row.gzip)} gzip > ${kb(limit)}`);
  }
  console.log(
    `${row.lazy ? "lazy " : "entry"} ${row.kind.padEnd(3)} ${row.name.padEnd(34)} ` +
      `${kb(row.raw).padStart(9)} raw  ${kb(row.gzip).padStart(8)} gzip`
  );
}

console.log(
  `\nentry js ${kb(entryJs)} / ${kb(LIMITS.entryJs)} · ` +
    `entry css ${kb(entryCss)} / ${kb(LIMITS.entryCss)} · ` +
    `all js ${kb(totalJs)} / ${kb(LIMITS.totalJs)}`
);

if (entryJs > LIMITS.entryJs) failures.push(`entry js ${kb(entryJs)} > ${kb(LIMITS.entryJs)}`);
if (entryCss > LIMITS.entryCss) failures.push(`entry css ${kb(entryCss)} > ${kb(LIMITS.entryCss)}`);
if (totalJs > LIMITS.totalJs) failures.push(`all js ${kb(totalJs)} > ${kb(LIMITS.totalJs)}`);

if (failures.length) {
  console.error("\nbudget failed:\n  " + failures.join("\n  "));
  process.exit(1);
}
console.log("budget ok");
