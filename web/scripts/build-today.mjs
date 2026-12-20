/**
 * Today's digest as a real HTML page.
 *
 * The app is a 3.6 KB shell with `<div id="root"></div>`: everything a search
 * engine or a reader without JavaScript sees is empty, and the cards have no
 * address of their own. This writes /today.html from the same snapshot the app
 * reads, with the topics, one idea per card, the quoted sentence and a link to
 * the post it came from.
 *
 * It runs before `vite build`; if the snapshot is missing the step is skipped
 * and the deploy still succeeds, because a stale page is worse than no page.
 */
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { renderToday } from "./today-html.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "..");
const dataPath = resolve(root, "public/data/digest.json");
const outPath = resolve(root, "public/today.html");

let digest;
try {
  digest = JSON.parse(readFileSync(dataPath, "utf8"));
} catch (error) {
  console.log(`· no digest at ${dataPath}, skipping /today (${error.code ?? error})`);
  process.exit(0);
}

const topics = digest.topics ?? [];
const ideas = digest.ideas ?? [];
const page = renderToday(digest);
if (!page) {
  console.log("· digest has no topics, skipping /today");
  process.exit(0);
}

writeFileSync(outPath, page, "utf8");
console.log(`· wrote /today.html: ${topics.length} topics, ${ideas.length} ideas`);
