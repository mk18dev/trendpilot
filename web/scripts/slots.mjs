/**
 * Which (platform × format) slots still need the model.
 *
 * A slot is not "done" just because a card sits in it: the engine fills its
 * slots with a structural template that never read the evidence, and on
 * 2026-12-14 fifteen of thirty-two cards shipped that way while the model was
 * asked only for the empty slots.
 *
 * The engine's digest does not always carry `source`: those cards were labelled
 * `engine` later by backfillCitations, so a missing source counts as engine
 * here. Reading it as "model-written" is what made the first attempt a no-op --
 * every engine slot looked taken, and nothing was rewritten.
 *
 * Engine slots come first (including formats the canonical list has no entry
 * for, such as linkedin/contrarian), then the canonical slots still free. The
 * topic's sentence pool decides how many cards may exist, so the list never
 * asks for more cards than the pool can cite.
 */
export function rewriteTargets(slots, existing, poolSize) {
  const budget = Math.min(slots.length, Math.max(1, Number(poolSize) || 0));
  const cards = (existing || []).filter((idea) => idea && idea.hook);
  const source = (idea) => idea.source ?? "engine";
  const bySlot = new Map(cards.map((idea) => [`${idea.platform}|${idea.format}`, idea]));
  const keptSlots = new Set(
    cards.filter((idea) => source(idea) !== "engine").map((idea) => `${idea.platform}|${idea.format}`)
  );
  const ordered = [];
  const seen = new Set();
  const push = (platform, format) => {
    const key = `${platform}|${format}`;
    if (seen.has(key) || keptSlots.has(key)) return;
    seen.add(key);
    ordered.push([platform, format]);
  };
  for (const idea of cards) {
    if (source(idea) === "engine") push(idea.platform, idea.format);
  }
  for (const [platform, format] of slots) push(platform, format);
  return ordered
    .slice(0, Math.max(0, budget - keptSlots.size))
    .map(([platform, format]) => ({
      platform,
      format,
      previousId: bySlot.get(`${platform}|${format}`)?.id ?? null,
    }));
}
