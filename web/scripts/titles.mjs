/**
 * Naming a topic the pipeline could not name in Persian.
 *
 * The pipeline drops a topic it cannot name, but only while at least MIN_TOPICS
 * named ones remain; below that it falls back to "موضوع داغ امروز · N" so an
 * offline demo still renders. On 2026-12-16 only two of eight topics had a
 * Persian heading before expansion, so six published with the placeholder while
 * every card on them was model-written Persian.
 *
 * A heading is a claim about the story, so it is written by the model from the
 * evidence and checked here: Persian, short, no quotes, no English, no digits
 * that the evidence does not contain. Deriving it mechanically from a card hook
 * was tried and produced "تشریح واقعی" and "تحلیل کوتاه" -- a format label, not
 * a name -- so a failed title leaves the honest placeholder in place.
 */
import { unsourcedNumbers } from "./facts.mjs";

const norm = (value) =>
  String(value ?? "")
    .replace(/\s+/g, " ")
    .trim();

const arabic = (text) => (String(text).match(/[\u0600-\u06FF]/g) || []).length;
const latin = (text) => (String(text).match(/[A-Za-z]/g) || []).length;

export const PLACEHOLDER_TITLE = /^موضوع داغ امروز/;

// A heading that is only a format label names nothing: mechanical repair
// produced exactly these on 2026-12-16 ("تشریح واقعی", "تحلیل کوتاه").
const LABEL_ONLY = new Set([
  "تحلیل",
  "تحلیل کوتاه",
  "تشریح واقعی",
  "رشته",
  "رشته‌ی توییتری",
  "چک‌لیست",
  "خلاف جریان",
  "جمع‌بندی",
  "مطالعه موردی",
]);

export function usableTitle(title, evidence = []) {
  const text = norm(title).replace(/^["'«]+|["'»]+$/g, "");
  if (text.length < 8 || text.length > 80) return false;
  if (LABEL_ONLY.has(text)) return false;
  if (arabic(text) < 8) return false;
  // A heading may name a product ("Hojo-TTS-Light V2") but must not become the
  // English headline it is replacing: two of seven topics kept their placeholder
  // on 2026-12-16 because the name only failed this check.
  if (latin(text) > 20 || latin(text) > arabic(text)) return false;
  if (/[{}]|\bnull\b|\[object/i.test(text)) return false;
  if (/[«»]/.test(text)) return false;
  return unsourcedNumbers(text, evidence).length === 0;
}

export function needsName(topic) {
  const label = norm(topic?.fa);
  return !label || PLACEHOLDER_TITLE.test(label);
}

/** Write one accepted title onto the topic and every card that carries it. */
export function applyTopicName(digest, key, title) {
  const topic = (digest.topics ?? []).find((item) => item.key === key);
  if (!topic) return false;
  const text = norm(title);
  if (!text) return false;
  topic.fa = text;
  for (const idea of digest.ideas ?? []) {
    if (idea.topic_key === key) idea.topic_fa = text;
  }
  return true;
}

/** The heading a card carries when it has no headline of its own. */
export function cardTitle(idea, topic) {
  return (
    norm(idea?.title) ||
    norm(idea?.topic_fa) ||
    norm(topic?.fa) ||
    norm(topic?.label) ||
    norm(idea?.topic)
  );
}

/**
 * Fill an empty card title from its own topic.
 *
 * `/today` writes `<h3>idea.title</h3>`, so 23 of 40 cards shipped on
 * 2026-12-19 with an empty heading: the expansion step set `title: ""` for
 * every model-written card while only engine fallbacks carried the topic name.
 */
export function backfillTitles(digest) {
  const byKey = new Map((digest?.topics ?? []).map((topic) => [topic.key, topic]));
  let fixed = 0;
  for (const idea of digest?.ideas ?? []) {
    if (norm(idea.title)) continue;
    const title = cardTitle(idea, byKey.get(idea.topic_key));
    if (!title) continue;
    idea.title = title;
    fixed += 1;
  }
  return fixed;
}
