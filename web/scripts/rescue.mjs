/**
 * Choosing a row out of a model answer, and deciding which slots a narrower,
 * per-slot ask has to rescue.
 *
 * On 2026-12-15 one topic ("hermes-agent") came back with zero usable hooks on
 * two whole-topic attempts and the digest shipped three engine cards plus one
 * template from it: the last engine cards in an otherwise model-written digest.
 * A batch of four long Persian hooks is a large single reply; asking one small
 * slot at a time is what recovers it.
 */

import { hasForeignScript } from "./facts.mjs";

const norm = (value) =>
  String(value ?? "")
    .replace(/\s+/g, " ")
    .trim();

const arabic = (text) => (String(text).match(/[\u0600-\u06FF]/g) || []).length;
const latin = (text) => (String(text).match(/[A-Za-z]/g) || []).length;

export function usableHook(hook) {
  const text = norm(hook);
  if (text.length < 18 || text.length > 240) return false;
  if (arabic(text) < 8) return false;
  if (hasForeignScript(text)) return false;
  if (latin(text) > arabic(text) * 0.8) return false;
  if (/[{}]|\bnull\b|\[object/i.test(text)) return false;
  // A card that talks about its own heading is not a post: the 2026-12-16
  // digest shipped "از موج «موضوع داغ امروز · ۴»" because the heading was still a
  // placeholder when the prompt was built.
  if (/موضوع داغ|تیتر خبر|این تیتر|در تیتر/.test(text)) return false;
  // Template scaffolding is never a hook: "اگر می‌خواهی از موج … این ۵ کار را
  // به ترتیب انجام بده" tells the reader about the template, not the story.
  if (/می‌خواهی از موج|کار را به ترتیب انجام بده|کار را انجام بده/.test(text)) return false;
  return true;
}

/** The row answering slot `index` (0-based), matched by `slot` then by order. */
export function pickRow(rows, index) {
  const list = Array.isArray(rows) ? rows : [];
  return list.find((item) => Number(item?.slot) === index + 1) ?? list[index] ?? {};
}

/** 0-based indexes of the slots that still have no usable hook. */
export function missingSlots(wanted, rows) {
  return wanted.map((_, index) => index).filter((index) => !usableHook(pickRow(rows, index)?.hook));
}

/** Put a single rescued row into the batch answer, keeping the slot numbering. */
export function mergeRow(rows, index, row) {
  const list = Array.isArray(rows) ? [...rows] : [];
  const at = list.findIndex((item) => Number(item?.slot) === index + 1);
  const value = { ...row, slot: index + 1 };
  if (at >= 0) list[at] = { ...list[at], ...value };
  else list.push(value);
  return list;
}
