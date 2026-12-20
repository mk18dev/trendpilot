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
  // A template card is an unfinished slot just like an engine card: its hook
  // is scaffolding wrapped around the topic label, so it must also be rewritten.
  const rewrite = (idea) => source(idea) === "engine" || source(idea) === "template";
  const bySlot = new Map(cards.map((idea) => [`${idea.platform}|${idea.format}`, idea]));
  const keptSlots = new Set(
    cards.filter((idea) => !rewrite(idea)).map((idea) => `${idea.platform}|${idea.format}`)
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
    if (rewrite(idea)) push(idea.platform, idea.format);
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
 * An engine or template card that survived expansion is not a finished post.
 *
 * Its hook is built from the topic label, never from the sources, so it can
 * carry a number no source contains: the 2026-12-16 digest published "۵ چیزی که
 * درباره «Jensen Huang…» یاد گرفتم" on a story whose evidence never said five,
 * and 2026-12-19 still shipped a template "اگر می‌خواهی از موج … این ۵ کار…".
 * When the topic already has a model-written card the leftover adds nothing a
 * reader can use, so it goes; a topic with only leftovers keeps them, because
 * an empty topic is worse than a thin one. The floor is the smoke gate's own
 * twenty-four cards, so a clean-up can never be what makes a digest unpublishable.
 */
export function dropLeftoverEngine(digest, floor = 10) {
  const ideas = digest.ideas ?? [];
  const written = new Set(
    ideas.filter((idea) => idea.source === "llm").map((idea) => idea.topic_key)
  );
  const kept = [];
  let dropped = 0;
  for (const idea of ideas) {
    const leftover =
      !idea.source || idea.source === "engine" || idea.source === "template";
    if (leftover && written.has(idea.topic_key) && ideas.length - dropped > floor) {
      dropped += 1;
      continue;
    }
    kept.push(idea);
  }
  digest.ideas = kept;
  return dropped;
}

/**
 * Drop cards whose hook fails validation, as long as their topic keeps at
 * least one usable card and the digest stays above the publish floor.
 *
 * `isValid` receives (idea, topic) so the caller can judge a hook against the
 * evidence of its own topic.
 */
export function dropInvalidCards(digest, isValid, floor = 10) {
  const ideas = digest.ideas ?? [];
  const byKey = new Map((digest.topics ?? []).map((topic) => [topic.key, topic]));
  const groups = new Map();
  for (const idea of ideas) {
    const key = idea.topic_key ?? "";
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(idea);
  }
  const bad = new Set();
  for (const [key, list] of groups) {
    const topic = byKey.get(key);
    const invalid = list.filter((idea) => !isValid(idea, topic));
    if (!invalid.length || invalid.length === list.length) continue;
    for (const idea of invalid) bad.add(idea);
  }
  const kept = [];
  let dropped = 0;
  for (const idea of ideas) {
    if (bad.has(idea) && ideas.length - dropped > floor) {
      dropped += 1;
      continue;
    }
    kept.push(idea);
  }
  digest.ideas = kept;
  return dropped;
}

