/**
 * A number in a hook must exist in the evidence.
 *
 * The prompt forbids inventing numbers, and the model invented them anyway: on
 * 2026-12-16 a single-post topic shipped "۲.۳ برابر", "۱.۸ ثانیه/توکن" and
 * "۹۲٪ فیدلیتی" while the source said none of it. A reader cannot tell an
 * invented benchmark from a measured one, so a hook carrying a number the
 * evidence does not contain is not publishable -- it is thrown away and the slot
 * is asked again, exactly like an English hook.
 */

const PERSIAN = /[\u06F0-\u06F9]/g;
const ARABIC = /[\u0660-\u0669]/g;

/** Latin digits for any Persian/Arabic-Indic ones. */
export function normalizeDigits(text) {
  return String(text ?? "")
    .replace(PERSIAN, (digit) => String(digit.charCodeAt(0) - 0x06f0))
    .replace(ARABIC, (digit) => String(digit.charCodeAt(0) - 0x0660));
}

/** Every number in the text, as a normalized string ("2.3", "92", "2027"). */
export function numbersIn(text) {
  return normalizeDigits(text).match(/\d+(?:[.,]\d+)?/g) ?? [];
}

/** Numbers in the hook that no source text mentions. */
export function unsourcedNumbers(hook, sources) {
  const known = new Set();
  for (const source of sources ?? []) {
    for (const number of numbersIn(source)) known.add(number);
  }
  return numbersIn(hook).filter((number) => !known.has(number));
}

/**
 * Scripts a Persian hook must never contain: a hook that mixes Chinese,
 * Cyrillic or Japanese characters is a model leak, not a Persian post.
 */
const FOREIGN_SCRIPT = /[\u0400-\u04ff\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]/;

export function hasForeignScript(text) {
  return FOREIGN_SCRIPT.test(String(text ?? ""));
}

const LATIN_TOKEN = /[A-Za-z][A-Za-z0-9+_.-]*/g;

function escapeRegExp(value) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/**
 * Latin words in a Persian hook that the evidence never used.
 *
 * The model leaked "debat" (instead of Persian "بحث"), "depan" (Indonesian),
 * "Agent", "oracle" and copied brand names into hooks. A real product name
 * from the evidence ("Gemini", "Swarmholler", "LLM") is fine; an English word
 * the sources never mention is not. Matching is case-insensitive and whole
 * token, so "debat" cannot hide inside "debate".
 */
export function unsourcedLatin(hook, sources) {
  const known = (sources ?? []).map((source) => String(source ?? "").toLowerCase()).join(" ");
  const missing = [];
  for (const raw of String(hook ?? "").match(LATIN_TOKEN) ?? []) {
    const token = raw.toLowerCase().replace(/[._-]+$/g, "");
    if (token.length < 2) continue;
    const probe = new RegExp(`(^|[^a-z0-9])${escapeRegExp(token)}([^a-z0-9]|$)`);
    if (!probe.test(known) && !missing.includes(raw)) missing.push(raw);
  }
  return missing;
}
