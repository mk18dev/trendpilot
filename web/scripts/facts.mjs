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
