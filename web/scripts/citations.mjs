/**
 * One card per sentence.
 *
 * The publish gate that gives every card a citation was not enough: a topic
 * with one quotable sentence carried thirteen cards because the pool was
 * consumed in order and then wrapped. The digest then said "80 cards, 80
 * citations" while 23 sentences stood behind them. A card that would have to
 * repeat a sentence another card already claims is dropped instead of being
 * padded with words it did not come from.
 */

/**
 * @param {Array<{topic_key?: string}>} ideas ranked cards, best first
 * @param {Map<string, number>} poolSize sentences available per topic key
 * @returns {Array} at most `poolSize.get(topic)` cards per topic, order kept
 */
export function capToQuotes(ideas, poolSize) {
  const used = new Map();
  const kept = [];
  for (const idea of ideas ?? []) {
    const key = String(idea?.topic_key ?? "");
    const limit = poolSize.get(key) ?? 0;
    const count = used.get(key) ?? 0;
    if (limit && count >= limit) continue;
    used.set(key, count + 1);
    kept.push(idea);
  }
  return kept;
}
