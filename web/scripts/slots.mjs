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

/**
 * An engine card that survived expansion is a structural line, not a post.
 *
 * Its hook is built from the topic label, never from the sources, so it can
 * carry a number no source contains: the 2026-12-16 digest published "۵ چیزی که
 * درباره «Jensen Huang…» یاد گرفتم" on a story whose evidence never said five.
 * When the topic already has a model-written card the engine card adds nothing a
 * reader can use, so it goes; a topic with only engine cards keeps them, because
 * an empty topic is worse than a thin one. The floor is the smoke gate's own
 * twenty-four cards, so a clean-up can never be what makes a digest unpublishable.
 */
export function dropLeftoverEngine(digest, floor = 24) {
  const ideas = digest.ideas ?? [];
  const written = new Set(
    ideas.filter((idea) => idea.source && idea.source !== "engine").map((idea) => idea.topic_key)
  );
  const kept = [];
  let dropped = 0;
  for (const idea of ideas) {
    const leftover = !idea.source || idea.source === "engine";
    if (leftover && written.has(idea.topic_key) && ideas.length - dropped > floor) {
      dropped += 1;
      continue;
    }
    kept.push(idea);
  }
  digest.ideas = kept;
  return dropped;
}
