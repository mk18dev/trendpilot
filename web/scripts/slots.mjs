/**
 * Which (platform × format) slots still need the model.
 *
 * A slot is not "done" just because a card sits in it: the engine fills its
 * slots with a structural template that never read the evidence, and on
 * 2026-12-14 fifteen of thirty-two cards shipped that way while the model was
 * asked only for the empty slots. The topic's sentence pool decides how many
 * cards may exist at all, so the model is asked for the slots the pool can
 * carry -- engine slots included, so they get rewritten rather than kept.
 */
export function rewriteTargets(slots, existing, poolSize) {
  const budget = Math.min(slots.length, Math.max(1, Number(poolSize) || 0));
  const cards = (existing || []).filter((idea) => idea && idea.hook);
  const bySlot = new Map(cards.map((idea) => [`${idea.platform}|${idea.format}`, idea]));
  const kept = cards.filter((idea) => idea.source !== "engine");
  const keptSlots = new Set(kept.map((idea) => `${idea.platform}|${idea.format}`));
  const wanted = [];
  for (const [platform, format] of slots.slice(0, budget)) {
    if (keptSlots.has(`${platform}|${format}`)) continue;
    const previous = bySlot.get(`${platform}|${format}`);
    wanted.push({ platform, format, previousId: previous?.id ?? null });
  }
  // Never ask for more cards than the pool can cite: the extra answers would be
  // paid for and then dropped by capToQuotes.
  return wanted.slice(0, Math.max(0, budget - keptSlots.size));
}
