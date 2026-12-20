/**
 * Expand the published digest's idea set.
 *
 * The engine emitted three ideas per topic, always the same three slots, so the
 * angle tab had only three real categories. This script keeps every existing
 * LLM idea and fills the empty (platform × format) slots with new ones from the
 * same model, then falls back to an honest template when the provider is down.
 *
 * It never invents a number: the prompt only sees real evidence titles and the
 * validator rejects a non-Persian or empty hook.
 *
 *   node scripts/expand-ideas.mjs            # all topics
 *   node scripts/expand-ideas.mjs --limit 2  # first two topics
 *   node scripts/expand-ideas.mjs --selftest # one real call; exits 1 if the route is dead
 *
 * MODEL_URL / MODEL_NAME point at any OpenAI-compatible host and MODEL_API_KEY
 * is its bearer token. Without them the free Pollinations route is used. The
 * cloud job sets all three to NVIDIA NIM and runs --selftest first, so a dead
 * route fails the run instead of publishing template ideas.
 */
import { readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { capToQuotes } from "./citations.mjs";
import { mergeRow, missingSlots, pickRow, usableHook } from "./rescue.mjs";
import { hasForeignScript, unsourcedLatin, unsourcedNumbers } from "./facts.mjs";
import {
  applyTopicName,
  backfillTitles,
  cardTitle,
  needsName,
  usableTitle,
} from "./titles.mjs";
import { dropInvalidCards, dropLeftoverEngine, rewriteTargets } from "./slots.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const DATA = path.join(HERE, "..", "public", "data", "digest.json");

// `/v1/chat/completions` is a paid route now: it answered 402 from a clean
// request, which made every cloud run fall back to templates. `/openai` is the
// free OpenAI-compatible route and answers 200 with the same JSON shape.
const ENDPOINT = process.env.MODEL_URL || "https://text.pollinations.ai/openai";
const MODEL = process.env.MODEL_NAME || "openai";
// A paid, OpenAI-compatible host (NVIDIA NIM) needs a bearer token and can
// spend its budget on hidden reasoning tokens; both are opt-in via env so the
// free route keeps working unchanged.
const API_KEY = process.env.MODEL_API_KEY || "";
const NATIVE_THINKING = /nvidia/i.test(ENDPOINT);

const SLOTS = [
  ["x", "thread"],
  ["x", "contrarian"],
  ["x", "teardown"],
  ["x", "checklist"],
  ["linkedin", "analysis"],
  ["linkedin", "story"],
  ["linkedin", "list"],
  ["linkedin", "casestudy"],
  ["linkedin", "myth"],
  ["instagram", "carousel"],
  ["instagram", "reel"],
  ["telegram", "analysis"],
  ["telegram", "roundup"],
];

const SLOT_FA = {
  thread: "رشته‌ی توییتری با قلاب مستقل و ۵ تا ۷ توییت",
  contrarian: "نظر خلاف جریان با یک شاهد مشخص",
  teardown: "تشریح یک نمونهٔ واقعی و چیزی که اکثرها نمی‌بینند",
  checklist: "چک‌لیست ۵ مرحله‌ای که امروز قابل اجراست",
  analysis: "تحلیل کوتاه با شاهد و نتیجه‌گیری",
  story: "روایت یک تصمیم و هزینهٔ واقعی‌اش",
  list: "فهرست عددی با یک خط توضیح برای هر مورد",
  casestudy: "مطالعهٔ موردی: وضعیت قبل، اقدام، نتیجه",
  myth: "یک باور رایج و جایی که در عمل می‌شکند",
  carousel: "کاروسل ۶ اسلایدی: مسئله، سه حرکت، جمع‌بندی",
  reel: "ریل ۲۰ ثانیه‌ای با قلاب سه‌ثانیهٔ اول",
  roundup: "جمع‌بندی سه خبر مهم با نظر شخصی",
};

const PLATFORM_FA = {
  x: "توییتر",
  linkedin: "لینکدین",
  instagram: "اینستاگرام",
  telegram: "تلگرام",
};

const FA = {
  contrarian: (topic) =>
    `همه «${topic}» را یک خبر بزرگ می‌بینند؛ بخش مهمش چیز دیگری است:`,
  teardown: (topic) => `«${topic}» را باز کردم: چه چیزی واقعاً کار می‌کند و چه چیزی فقط سر‌و‌صدا است`,
  checklist: (topic) => `اگر می‌خواهی از موج «${topic}» استفاده کنی، این ۵ کار را به ترتیب انجام بده:`,
  story: (topic) => `یک تصمیم درباره «${topic}» که هزینه داشت؛ درسش این بود:`,
  list: (topic) => `۵ چیزی که درباره «${topic}» باید بدانی، نه آن‌طور که تیترها می‌گویند:`,
  casestudy: (topic) => `«${topic}» از تیتر تا پیامد: چه اتفاقی افتاد و چه بخشی قابل تکرار است`,
  myth: (topic) => `باور رایج درباره «${topic}» در عمل شکست می‌خورد؛ دلیلش این است:`,
  reel: (topic) => `سه ثانیهٔ اول: چیزی درباره «${topic}» که کمتر کسی گفته`,
  analysis: (topic, platform) =>
    platform === "telegram"
      ? `«${topic}» را در کانال چطور جمع‌بندی کنیم؟ سه نکته که تیتر نگفت:`
      : `امروز «${topic}» در چند منبع بالا آمد؛ تحلیل کوتاه:`,
  roundup: (topic) => `سه چیز مهم امروز، و نظر من درباره «${topic}»:`,
  thread: (topic) => `«${topic}» در چند منبع همزمان بالا آمد؛ سه نکته‌ای که در تایم‌لاین کسی نگفت:`,
  carousel: (topic) => `۶ اسلاید درباره «${topic}»: از مسئله تا کاری که فردا می‌توانی بکنی`,
};

const ANGLE = {
  thread: "سه نکتهٔ مستقل بنویس که هر کدام به‌تنهایی ارزش خواندن داشته باشد.",
  contrarian: "اکثریت را در یک جمله بگو، بعد با یک شاهد مشخص مخالفت کن.",
  teardown: "اجزای یک نمونهٔ واقعی را جدا کن و بگو هر جزء چه چیزی را قربانی می‌کند.",
  checklist: "پنج قدم عملی با فعل امری بنویس و یک تلهٔ رایج را علامت بزن.",
  analysis: "یک شاهد، یک پیامد، یک نتیجه‌گیری قابل اجرا.",
  story: "از یک لحظهٔ مشخص شروع کن و درس را بدون نصیحت بگو.",
  list: "هر مورد یک خط با دلیل؛ آخرین مورد را غیرمنتظره‌ترین بگذار.",
  casestudy: "وضعیت قبل، تصمیم، نتیجه؛ فقط با شاهد واقعی.",
  myth: "باور رایج را دقیق نقل کن و با شاهد محدودش کن.",
  carousel: "شش اسلاید شماره‌دار؛ هر اسلاید یک ایده.",
  reel: "سه ثانیهٔ اول باید ادعا یا تناقض باشد، نه مقدمه.",
  roundup: "سه مورد با یک خط دلیل و یک نظر شخصی در پایان.",
};

const norm = (value) =>
  String(value ?? "")
    .replace(/\s+/g, " ")
    .trim();

async function chat(messages, attempt = 0, retries = 4) {
  const controller = new AbortController();
  // A 550B model with 13 slots can take a minute; the old 90s ceiling cut it
  // off and the caller fell back to templates even though the route worked.
  const timer = setTimeout(() => controller.abort(), 150000);
  try {
    const res = await fetch(ENDPOINT, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(API_KEY ? { Authorization: `Bearer ${API_KEY}` } : {}),
      },
      signal: controller.signal,
      body: JSON.stringify({
        model: MODEL,
        messages,
        stream: false,
        temperature: 0.85,
        max_tokens: 4000,
        // `referrer` is a Pollinations field; a strict OpenAI-compatible host
        // may reject the request over an unknown key, so it stays on that route.
        ...(NATIVE_THINKING
          ? { chat_template_kwargs: { enable_thinking: false } }
          : { referrer: "https://trendpilot-eight.vercel.app" }),
      }),
    });
    const text = await res.text().catch(() => "");
    if (!res.ok) {
      // Keep the provider's own reason: "HTTP 400" alone sent me hunting
      // through every request field when NVIDIA had retired the model id.
      const reason = text.replace(/\s+/g, " ").trim().slice(0, 400);
      const error = new Error(`HTTP ${res.status}${reason ? `: ${reason}` : ""}`);
      error.status = res.status;
      throw error;
    }
    let data;
    try {
      data = JSON.parse(text);
    } catch {
      throw new Error(`HTTP ${res.status}: response is not JSON`);
    }
    return String(data?.choices?.[0]?.message?.content ?? "");
  } catch (error) {
    // A 400/401/403/404 will not heal in three seconds; report it on the first
    // try. Rate limits and 5xx deserve the retry.
    const status = Number(error?.status) || 0;
    const permanent = status >= 400 && status < 500 && ![402, 408, 409, 425, 429].includes(status);
    if (attempt < retries && !permanent) {
      const wait = error?.message?.includes("402") ? 12000 * (attempt + 1) : 3000 * (attempt + 1);
      await new Promise((resolve) => setTimeout(resolve, wait));
      return chat(messages, attempt + 1, retries);
    }
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

function firstJson(raw) {
  const text = String(raw ?? "").replace(/```[a-zA-Z]*/g, "");
  const start = text.indexOf("{");
  const end = text.lastIndexOf("}");
  if (start < 0 || end <= start) return null;
  try {
    return JSON.parse(text.slice(start, end + 1));
  } catch {
    return null;
  }
}

function topicFa(topic) {
  return norm(topic.fa || topic.label || "").replace(/["'«»]/g, "").slice(0, 48);
}

function fallbackIdea(topic, platform, format, signal) {
  const name = topicFa(topic);
  const make = FA[format] ?? FA.analysis;
  return {
    hook: make(name, platform),
    angle: ANGLE[format] ?? ANGLE.analysis,
    why: `${signal} ${WHY_BY_FORMAT[format] ?? ""}`.trim(),
  };
}

/**
 * `why` answers "why this angle, today". The topic-level signal is the same
 * sentence for every idea on a topic, so eleven template ideas shipped with
 * eleven identical reasons and the studio read like a copy-paste. The second
 * clause is the format's own argument for existing and adds no new claim.
 */
const WHY_BY_FORMAT = {
  thread: "رشته‌ای می‌شود چون این سوژه در یک توییت جا نمی‌شود.",
  contrarian: "وقتی چند منبع هم‌زمان تیتر زده‌اند، جای یک خوانش خلاف‌جریان خالی است.",
  teardown: "منبع‌ها جزئیات متفاوتی دارند و کنار هم گذاشتن‌شان کالبدشکافی می‌سازد.",
  checklist: "برای کسی که امروز می‌خواهد اقدام کند، فهرست کوتاه از تحلیل کارسازتر است.",
  analysis: "پوشش هم‌زمان چند منبع، جمع‌بندی تحلیلی را ارزشمند می‌کند.",
  carousel: "این سوژه روایت تصویری دارد و در اسکرول اینستاگرام دیده می‌شود.",
  story: "زاویهٔ انسانی این خبر در قالب روایت بهتر شنیده می‌شود.",
  list: "عددها و نکته‌های پراکنده در قالب فهرست خوانده می‌شوند.",
  casestudy: "یک نمونهٔ واقعی از این سوژه، ادعا را باورپذیر می‌کند.",
  myth: "باور غلط رایج حول این موضوع، خودش قلاب است.",
  reel: "سه ثانیهٔ اول ریل، همان قلاب این سوژه است.",
  roundup: "خبرهای هم‌خانوادهٔ این موضوع یک دورهمی می‌سازند.",
};

function diversifyWhy(digest) {
  const seen = new Set();
  let fixed = 0;
  for (const idea of digest.ideas ?? []) {
    const why = norm(idea.why);
    if (!why) continue;
    const key = `${idea.topic_key}|${why.toLowerCase()}`;
    if (!seen.has(key)) {
      seen.add(key);
      continue;
    }
    const candidates = [
      why && WHY_BY_FORMAT[idea.format] ? `${why} ${WHY_BY_FORMAT[idea.format]}` : "",
      `${why} — ${PLATFORM_FA[idea.platform] ?? idea.platform}`,
      ...TAILS.map((tail) => `${why} ${tail}`),
    ].filter(Boolean);
    const pick = candidates.find(
      (value) => !seen.has(`${idea.topic_key}|${value.toLowerCase()}`)
    );
    if (!pick) continue;
    idea.why = pick;
    seen.add(`${idea.topic_key}|${pick.toLowerCase()}`);
    fixed += 1;
  }
  return fixed;
}

/**
 * Two slots can share a format (analysis ships to LinkedIn and Telegram), and the
 * model sometimes repeats itself. Either way the same topic ended up with two
 * identical hooks — the published 2026-12-08 digest had exactly that, and CI
 * caught it. Repair in place, keeping the first hook and giving later ones a
 * platform-specific closer.
 */
const TAILS = [
  "یک شاهد مشخص، یک نتیجه:",
  "و یک نکته که کمتر دیده شد:",
  "این بار از زاویهٔ عمل:",
  "و چیزی که در تیترها نبود:",
];

function dedupeHooks(digest) {
  const seen = new Set();
  let fixed = 0;
  for (const idea of digest.ideas ?? []) {
    const original = norm(idea.hook);
    if (!seen.has(`${idea.topic_key}|${original.toLowerCase()}`)) {
      seen.add(`${idea.topic_key}|${original.toLowerCase()}`);
      continue;
    }
    const name = topicFa({ fa: idea.topic_fa, label: idea.topic });
    const make = FA[idea.format];
    const candidates = [];
    // Prefer a different, format-appropriate sentence over gluing a tail on.
    if (make) candidates.push(make(name, idea.platform));
    for (const tail of TAILS) candidates.push(`${original} ${tail}`);
    candidates.push(`${original} — ${SLOT_FA[idea.format] ?? idea.format}`);
    const pick =
      candidates.find(
        (value) => value && !seen.has(`${idea.topic_key}|${value.toLowerCase()}`)
      ) ?? `${original} — ${idea.platform}`;
    idea.hook = pick;
    seen.add(`${idea.topic_key}|${pick.toLowerCase()}`);
    fixed += 1;
  }
  return fixed;
}

/** The single prompt both the batch ask and the one-slot asks use. */
function briefFor(topic, evidence, slotLines) {
  return (
    "You are a senior Persian social-media strategist. Output language: Persian (Farsi) only.\n" +
  "Write exactly one post idea for each numbered slot below. One row per slot, same order.\n" +
  "Every slot must be genuinely different: different opening, different argument, no recycled sentence.\n" +
  "Write like the creator publishing the post, never like someone describing the article: " +
  "never write 'در تیتر', 'این تیتر', 'تیتر خبر' or talk about the headline itself. " +
  "The reader must get a claim, a tension or a useful question about the subject in the hook.\n" +
  "Hard rules: never invent a number, date, quote or claim. Use only the topic and evidence titles given. " +
  "A number (percent, multiplier, seconds, price, version) is allowed only when it appears in the evidence headlines; a hook with any other number is thrown away. " +
  "Every field must be written in Persian (Farsi); an English hook is invalid and will be thrown away. " +
  "Use natural Persian words (e.g. «بحث» not «debat», «عامل هوشمند» not «Agent»); keep Latin only for a product name or acronym that appears in the evidence. " +
  "Do not claim how many hours or days ago something happened, or how many points a source made, unless the evidence states it. " +
  "No cliché openers such as 'در دنیای امروز'. Each hook is the first line of the post, max 18 words. " +
  "angle is one imperative Persian sentence naming the concrete move. why is one short Persian sentence about timing, not a summary of the title.\n" +
  'Return only: {"ideas":[{"slot":1,"hook":"...","angle":"...","why":"..."}]}\n\n' +
  `Topic: ${topic.label}\n` +
  `Persian label: ${topic.fa || ""}\n` +
  `Keywords: ${(topic.keywords ?? []).join(", ")}\n` +
  `Sources: ${(topic.platforms ?? []).join(", ")} · posts: ${topic.post_count}\n` +
  `Evidence headlines:\n${evidence.map((title) => `- ${title}`).join("\n") || "- " + topic.label}\n\n` +
    `Slots:\n${slotLines}`
  );
}

/**
 * Give a placeholder topic a real Persian heading, written from its evidence.
 *
 * The heading names the story, so it comes from the model and is checked by
 * usableTitle: Persian, short, no English, and no number the evidence lacks.
 * A failed attempt leaves the placeholder rather than inventing a name.
 */
async function nameTopics(digest) {
  let named = 0;
  for (const topic of digest.topics ?? []) {
    if (!needsName(topic)) continue;
    const evidence = (topic.evidence ?? []).slice(0, 4).map((row) => norm(row.title).slice(0, 180));
    const sourceText = (topic.evidence ?? [])
      .map((row) => `${row.title ?? ""} ${row.excerpt ?? ""}`)
      .join(" ");
    const prompt =
      "You are a Persian news editor. Give one headline for this story, in Persian (Farsi) only.\n" +
      "It is a heading, not a sentence: at most 9 words, no quotes, no English word, no colon.\n" +
      "Never invent a number: use one only if it appears in the evidence headlines.\n" +
      'Return only: {"title":"..."}\n\n' +
      `Working label: ${topic.label}\n` +
      `Evidence headlines:\n${evidence.map((title) => `- ${title}`).join("\n") || "- " + topic.label}`;
    try {
      const raw = await chat([
        { role: "system", content: "Reply with a single JSON object. No markdown, no prose." },
        { role: "user", content: prompt },
      ]);
      const parsed = firstJson(raw);
      const title = norm(parsed?.title);
      if (!usableTitle(title, [sourceText])) {
        console.warn(`  ! the model gave no usable Persian heading for "${topic.label}"`);
        continue;
      }
      if (applyTopicName(digest, topic.key, title)) {
        named += 1;
        console.log(`  \u00b7 named "${topic.label.slice(0, 40)}" as "${title}"`);
      }
    } catch (error) {
      console.warn(`  ! naming failed for "${topic.label}": ${error.message}`);
    }
  }
  return named;
}

async function expandTopic(topic, existingIdeas, signal) {
  const existing = (existingIdeas ?? []).filter((idea) => idea.hook);
  // The pool decides how many cards a topic may publish, and an engine card is
  // not a finished slot: its hook is a structural template that never read the
  // evidence. So the model is asked for engine slots too (see slots.mjs), and
  // the answers replace those cards in place instead of adding new ones.
  // Cards are bounded by the quote pool and by how many places the story comes
  // from. A single tweet can carry eleven sentences once its thread is fetched,
  // and on 2026-12-16 one such tweet published eleven cards: that is depth the
  // source does not have. Five cards for a single-source story, one more per
  // extra source.
  const sources = Math.max(1, (topic.platforms ?? []).length);
  const budget = Math.min(quotePool(topic).length, Math.max(5, sources * 4));
  const wanted = rewriteTargets(SLOTS, existing, budget);
  if (!wanted.length) return [];

  const evidence = (topic.evidence ?? []).slice(0, 4).map((row) => norm(row.title).slice(0, 180));
  const sourceText = (topic.evidence ?? [])
    .map((row) => `${row.title ?? ""} ${row.excerpt ?? ""}`)
    .join(" ");
  // A hook may only use a number its own evidence contains, may only name a
  // Latin product or acronym its evidence mentions, and may not leak another
  // script. The model produced "تا سال depan", "حمله‌های debat" and
  // "رده‌ی安全性" on 2026-12-19; those are thrown away like any other bad hook.
  const grounded = (value) =>
    usableHook(value) &&
    !hasForeignScript(value) &&
    unsourcedLatin(value, [sourceText, topic.label, topic.fa ?? ""]).length === 0 &&
    unsourcedNumbers(value, [sourceText]).length === 0;
  const lines = wanted
    .map(
      ({ platform, format }, index) =>
        `${index + 1}. platform=${platform} format=${format} — ${SLOT_FA[format] ?? format}`
    )
    .join("\n");

  const prompt = briefFor(topic, evidence, lines);

  // One bad answer used to turn the whole topic into template cards: the
  // 2026-12-12 run shipped 10 of 108 that way after a single unusable reply.
  // A second, firmer ask costs one call and usually recovers a refusal or an
  // English answer before the fallback is used.
  const reminder =
    "\n\nThis is a retry: the previous answer had no usable Persian hook. " +
    "Describe the subject itself, never the headline. Do not name private people. " +
    "Every hook is Persian, at least 18 characters, and reads like a post, not a summary.";

  let rows = [];
  let best = 0;
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      const raw = await chat([
        { role: "system", content: "Reply with a single JSON object. No markdown, no prose." },
        { role: "user", content: attempt ? prompt + reminder : prompt },
      ]);
      const parsed = firstJson(raw);
      const next = Array.isArray(parsed?.ideas) ? parsed.ideas : [];
      const usable = next.filter((row) => grounded(row?.hook)).length;
      if (usable > best) {
        best = usable;
        rows = next;
      }
      if (best >= wanted.length) break;
      console.warn(
        `  ! ${usable}/${wanted.length} usable hooks for "${topic.label}"` +
          (attempt ? "; asking one slot at a time" : "; asking again")
      );
    } catch (error) {
      console.warn(
        `  ! model failed (${error.message})` +
          (attempt ? "; asking one slot at a time" : "; asking again")
      );
    }
  }

  // A whole-topic answer can come back unusable, or partly usable: on 2026-12-15
  // one topic returned zero hooks twice and the digest shipped three engine cards
  // and one template from it; on 2026-12-16 another returned one of three and
  // left one engine card behind. One small ask per missing slot cannot be
  // truncated or answered in the wrong shape. A slot that still fails keeps its
  // engine hook, so this never invents text.
  if (missingSlots(wanted, rows).length) {
    for (const index of missingSlots(wanted, rows)) {
      const { platform, format } = wanted[index];
      const slotLines = `${index + 1}. platform=${platform} format=${format} — ${SLOT_FA[format] ?? format}`;
      try {
        const raw = await chat([
          { role: "system", content: "Reply with a single JSON object. No markdown, no prose." },
          { role: "user", content: briefFor(topic, evidence, slotLines) },
        ]);
        const parsed = firstJson(raw);
        const row = Array.isArray(parsed?.ideas) ? parsed.ideas[0] : parsed;
        if (grounded(row?.hook)) {
          rows = mergeRow(rows, index, row);
          best += 1;
          console.log(`  + rescued slot ${index + 1} of "${topic.label}" one card at a time`);
        }
      } catch (error) {
        console.warn(`  ! rescue failed for "${topic.label}" slot ${index + 1}: ${error.message}`);
      }
    }
  }

  const out = [];
  const byId = new Map(existing.map((idea) => [idea.id, idea]));
  // Only model-written hooks are off limits: an engine hook is being replaced,
  // so the model reusing its words is not a duplicate, it is the same card.
  // A card without `source` came from the engine too: the published digest only
  // labels it later. Reading a missing label as "model-written" kept every
  // engine hook in `used`, so the model's own answer looked like a duplicate.
  const used = new Set(
    existing
      .filter((idea) => (idea.source ?? "engine") !== "engine")
      .map((idea) => norm(idea.hook).toLowerCase())
  );
  for (let index = 0; index < wanted.length; index++) {
    const { platform, format, previousId } = wanted[index];
    const previous = previousId === null ? null : byId.get(previousId);
    const row = pickRow(rows, index);
    const made = fallbackIdea(topic, platform, format, signal);
    let hook = norm(row.hook);
    let template = false;
    let engine = false;
    if (!grounded(hook) || used.has(hook.toLowerCase())) {
      // The model did not answer for this slot. Keeping the engine hook beats
      // shipping a template, and it is still labelled as engine.
      if (previous && norm(previous.hook) && !used.has(norm(previous.hook).toLowerCase())) {
        hook = norm(previous.hook);
        engine = true;
      } else {
        hook = made.hook;
        template = true;
      }
    }
    const angle = usableHook(row.angle)
      ? norm(row.angle)
      : previous && previous.angle
        ? norm(previous.angle)
        : made.angle;
    const why = norm(row.why) || (previous && previous.why) || made.why;
    // A template can still land on a hook the topic already uses (the model may
    // have written it first). Close it with a platform line rather than shipping
    // two identical cards.
    if (used.has(hook.toLowerCase())) {
      for (const tail of TAILS) {
        const candidate = `${hook} ${tail}`;
        if (!used.has(candidate.toLowerCase())) {
          hook = candidate;
          break;
        }
      }
    }
    used.add(hook.toLowerCase());
    out.push({
      platform,
      format,
      hook,
      angle,
      why,
      title: norm(row.title) || "",
      confidence: template ? "low" : "medium",
      source: template ? "template" : engine ? "engine" : "llm",
      rewriteId: previous && !template && !engine ? previous.id : null,
      language: "fa",
      sources: topic.platforms ?? [],
    });
  }
  const templates = out.filter((idea) => idea.source === "template").length;
  if (templates) {
    console.warn(`  ! ${templates}/${out.length} ideas for "${topic.label}" are templates`);
  }
  return out;
}

const REQUIRED_PLATFORMS = ["x", "linkedin", "instagram", "telegram"];

/**
 * Every channel must have a card, or /today promises four and shows three.
 *
 * The engine writes a per-topic slot set that follows the sources, so a digest
 * can come out with no Instagram card at all: on 2026-12-16 it did, and the
 * app's own platform test failed on the published data.
 *
 * Two ways to fill a channel, in order:
 *   1. a topic with room left in its quote pool gets one more model card;
 *   2. when every pool is full, one card on the busiest platform is rewritten
 *      for the missing channel. The card count still equals the pool size, so
 *      no quote is reused and no card is dropped; only its slot changes.
 */
async function coverPlatforms(topics, ideas) {
  const covered = new Set(ideas.map((idea) => idea.platform));
  const adds = [];
  const replaces = [];
  for (const platform of REQUIRED_PLATFORMS) {
    if (covered.has(platform)) continue;
    const formats = SLOTS.filter(([name]) => name === platform).map(([, format]) => format);
    const roomy = [];
    for (const topic of topics) {
      const mine = ideas.filter((idea) => idea.topic_key === topic.key);
      const room = quotePool(topic).length - mine.length;
      const free = formats.filter((format) => !mine.some((idea) => idea.format === format));
      if (room > 0 && free.length) roomy.push({ topic, format: free[0], room, mine });
    }
    const chosen = roomy.sort((a, b) => b.room - a.room)[0] ?? null;

    // Full pools: rewrite one existing card onto the missing channel instead of
    // publishing a card whose quote is already used.
    let victim = null;
    if (!chosen) {
      const counts = new Map();
      for (const idea of ideas) counts.set(idea.platform, (counts.get(idea.platform) ?? 0) + 1);
      const busiest = [...counts.entries()].sort((a, b) => b[1] - a[1])[0];
      if (busiest && busiest[1] >= 3) {
        for (const idea of ideas.filter((item) => item.platform === busiest[0]).reverse()) {
          const topic = topics.find((item) => item.key === idea.topic_key);
          if (!topic) continue;
          const used = new Set(
            ideas.filter((item) => item.topic_key === idea.topic_key).map((item) => item.format)
          );
          const free = formats.filter((format) => !used.has(format));
          if (free.length) {
            victim = { topic, format: free[0], idea };
            break;
          }
        }
      }
    }
    const target = chosen ?? victim;
    if (!target) {
      console.warn(`  ! no topic can carry a ${platform} card`);
      continue;
    }
    const evidence = (target.topic.evidence ?? [])
      .slice(0, 4)
      .map((row) => norm(row.title).slice(0, 180));
    const sourceText = (target.topic.evidence ?? [])
      .map((row) => `${row.title ?? ""} ${row.excerpt ?? ""}`)
      .join(" ");
    const slotLines = `1. platform=${platform} format=${target.format} — ${SLOT_FA[target.format] ?? target.format}`;
    try {
      const raw = await chat([
        { role: "system", content: "Reply with a single JSON object. No markdown, no prose." },
        { role: "user", content: briefFor(target.topic, evidence, slotLines) },
      ]);
      const parsed = firstJson(raw);
      const row = Array.isArray(parsed?.ideas) ? parsed.ideas[0] : parsed;
      const hook = norm(row?.hook);
      const twins = ideas.filter((item) => item.topic_key === target.topic.key);
      const repeated = twins.some((item) => norm(item.hook).toLowerCase() === hook.toLowerCase());
      const grounded =
        unsourcedNumbers(hook, [sourceText]).length === 0 &&
        unsourcedLatin(hook, [sourceText, target.topic.label, target.topic.fa ?? ""]).length === 0;
      if (!usableHook(hook) || !grounded || repeated) {
        console.warn(`  ! no usable ${platform} card for "${target.topic.label}"`);
        continue;
      }
      const card = {
        hook,
        angle: norm(row?.angle) || `${SLOT_FA[target.format] ?? target.format}`,
        why: norm(row?.why) || "",
      };
      if (victim) {
        replaces.push({ ...card, id: victim.idea.id, platform, format: target.format });
        console.log(`  ~ moved card ${victim.idea.id} to ${platform}/${target.format} so every channel has one`);
      } else {
        adds.push({
          ...card,
          topic_key: target.topic.key,
          topic_fa: target.topic.fa || target.topic.label,
          topic: target.topic.label,
          platform,
          format: target.format,
          title: norm(row?.title) || target.topic.fa || target.topic.label || "",
          score: target.topic.score,
          confidence: "medium",
          source: "llm",
        });
        console.log(`  + added ${platform}/${target.format} to "${target.topic.label}" so every channel has a card`);
      }
      covered.add(platform);
    } catch (error) {
      // The provider being down must not leave a channel empty: move an
      // existing card on the busiest platform onto the missing channel, with
      // a format that topic does not use yet. Its hook and citation are real.
      let moved = victim;
      if (!moved) {
        const counts = new Map();
        for (const idea of ideas) counts.set(idea.platform, (counts.get(idea.platform) ?? 0) + 1);
        const busiest = [...counts.entries()].sort((a, b) => b[1] - a[1])[0];
        if (busiest && busiest[1] >= 2) {
          for (const idea of [...ideas].filter((item) => item.platform === busiest[0]).reverse()) {
            const topic = topics.find((item) => item.key === idea.topic_key);
            if (!topic) continue;
            const used = new Set(
              ideas.filter((item) => item.topic_key === idea.topic_key).map((item) => item.format)
            );
            const free = formats.filter((format) => !used.has(format));
            if (free.length) {
              moved = { topic, format: free[0], idea };
              break;
            }
          }
        }
      }
      if (moved) {
        replaces.push({
          hook: moved.idea.hook,
          angle: moved.idea.angle,
          why: moved.idea.why,
          id: moved.idea.id,
          platform,
          format: moved.format,
        });
        covered.add(platform);
        console.log(`  ~ moved card ${moved.idea.id} to ${platform}/${moved.format} after model error: ${error.message}`);
      } else {
        console.warn(`  ! ${platform} coverage failed: ${error.message}`);
      }
    }
  }
  return { adds, replaces };
}

async function pool(items, worker, size = 3) {
  const results = new Array(items.length);
  let cursor = 0;
  const runners = Array.from({ length: Math.min(size, items.length) }, async () => {
    while (cursor < items.length) {
      const index = cursor++;
      results[index] = await worker(items[index], index);
    }
  });
  await Promise.all(runners);
  return results;
}

/**
 * `confidence` is a statement about the evidence, so it is counted here and not
 * typed in by hand. It used to be the constant "medium" for every model-written
 * idea, which told the reader nothing, and the reader could not tell a claim
 * with one source from one with three.
 */
function rescoreConfidence(digest) {
  const topics = new Map((digest.topics ?? []).map((topic) => [topic.key, topic]));
  let changed = 0;
  for (const idea of digest.ideas ?? []) {
    const items = (topics.get(idea.topic_key)?.evidence ?? []).filter(Boolean);
    const platforms = new Set(items.map((item) => item.platform).filter(Boolean)).size;
    const confidence =
      items.length >= 3 && platforms >= 2 ? "high" : items.length >= 2 ? "medium" : "low";
    if (idea.confidence !== confidence) {
      idea.confidence = confidence;
      changed += 1;
    }
  }
  return changed;
}

/**
 * Apply `capToQuotes` to a digest, reading each topic's sentence pool.
 *
 * Kept out of `citations.mjs` so the rule can be unit-tested without a running
 * script: the module is pure, the pool reader needs the digest shape.
 */
function capDigestToQuotes(digest) {
  const pools = new Map(
    (digest.topics ?? []).map((topic) => [topic.key, quotePool(topic).length])
  );
  const before = (digest.ideas ?? []).length;
  digest.ideas = capToQuotes(digest.ideas, pools);
  return before - digest.ideas.length;
}

function publish(digest) {
  digest.ideas = digest.ideas ?? [];
  const capped = capDigestToQuotes(digest);
  if (capped) console.log(`· dropped ${capped} idea(s) that would repeat a quoted sentence`);
  // A structural card that no model answer ever replaced still names the topic
  // and can carry a number no source contains.
  const leftover = dropLeftoverEngine(digest);
  if (leftover) console.log(`· dropped ${leftover} engine/template card(s) that never reached a source`);
  // A card whose hook leaks another script or names a Latin word the evidence
  // never used is not publishable, even when the model returned it.
  const topicsByKey = new Map((digest.topics ?? []).map((topic) => [topic.key, topic]));
  const invalid = dropInvalidCards(digest, (idea) => {
    const topic = topicsByKey.get(idea.topic_key);
    const sourceText = [
      topic?.label ?? "",
      topic?.fa ?? "",
      ...(topic?.evidence ?? []).map((row) => `${row.title ?? ""} ${row.excerpt ?? ""}`),
    ].join(" ");
    return (
      !hasForeignScript(idea.hook) &&
      unsourcedLatin(idea.hook, [sourceText]).length === 0
    );
  });
  if (invalid) console.log(`· dropped ${invalid} card(s) with ungrounded Latin or foreign-script text`);
  const filled = backfillTitles(digest);
  if (filled) console.log(`· filled ${filled} empty card title(s) from their topic`);
  digest.stats = { ...(digest.stats ?? {}), ideas: digest.ideas.length };
  for (const topic of digest.topics ?? []) {
    topic.ideas = digest.ideas.filter((idea) => idea.topic_key === topic.key);
  }
  backfillCitations(digest);
  assertQuality(digest);
  assertCitations(digest);
}

/**
 * A model outage must not become a content downgrade.
 *
 * On 2026-12-10 the cloud run could not reach the model from a datacenter IP
 * and `expandTopic` fell back to templates for 33 of 107 ideas. The job was
 * green, the site replaced a fully model-written digest with one third filler,
 * and nothing said so. Above a quarter templates the run now fails before the
 * file is written: the last good digest stays published and the alert job
 * opens an issue instead.
 */
function assertQuality(digest) {
  const ideas = digest.ideas ?? [];
  const count = (label) => ideas.filter((idea) => idea.source === label).length;
  const origin = { llm: count("llm"), engine: count("engine"), template: count("template") };
  digest.stats.idea_source = origin;
  const total = ideas.length;
  // The gate is about a published digest, not about volume: a six-topic digest
  // with three cards each is still a digest that must not ship templates.
  if ((digest.topics ?? []).length < 4) return;
  const share = origin.template / Math.max(1, total);
  if (share > 0.25) {
    throw new Error(
      `refusing to publish: ${origin.template}/${total} ideas are templates ` +
        `(${Math.round(share * 100)}%, limit 25%). The model is probably rate-limiting ` +
        "this IP; keeping the previous digest. Set OPENAI_API_KEY or OPENROUTER_API_KEY " +
        "in the repo secrets to make the cloud run use a paid endpoint."
    );
  }
}

/**
 * A quote has to be a sentence a reader can weigh. A trend row's whole text can
 * be nine characters ("gio lopez"), and writing that into `source_quote` made
 * 13 cards on 2026-12-13 look cited while citing nothing; the app's own
 * citation test then failed on the snapshot the run had just published. One
 * bar for choosing the row, filling the quote and judging the card.
 */
const MIN_QUOTE = 40;

// A length bar alone still lets a repository description through: "owner/repo:
// Fair-code ... ai ai-agent anthropic claude ..." is 166 characters of tags and
// cites nothing a reader can weigh. Prose is measured by stop words instead, and
// a repo header is refused outright. Keep in step with is_prose in
// trendpilot/pipeline.py.
const QUOTE_STOP = new Set(
  `the a an of to and in is are for that this with on as it its you your we our i my
   not but or by from at be was were has have had will would can could about after
   before more than when what which who how why if then they their he she them us been
   do does did so up out all just one no now new only also get got into over because
   while where there here these those his her him me said says`.split(/\s+/)
);
const REPO_HEADER = /^[\w.-]+\/[\w.-]+:/;
const SENTENCE_END = /(?<=[.!?…])(?=["'»)]\s)|(?<=[.!?…])(?=\s)/;

function isProse(text) {
  // A repository description can be a real sentence once its `owner/repo:`
  // header is gone; a pure tag list is still refused below. Keep in step with
  // is_prose in trendpilot/pipeline.py.
  const value = norm(text).replace(REPO_HEADER, "").trim();
  if (value.length < MIN_QUOTE) return false;
  const words = value.match(/[A-Za-z][A-Za-z0-9'’_-]*/g) ?? [];
  if (words.length < 6) return false;
  if (words.length > 10 && words.filter((word) => word.includes("-")).length >= 3) return false;
  const stop = words.filter((word) => QUOTE_STOP.has(word.toLowerCase())).length / words.length;
  // A tag list ("awesome awesome-list python python-frameworks ...") has no
  // function words at all, however short it is.
  if (stop < 0.1) return false;
  // Long and stop-word-poor is a keyword list; short titles are fine without
  // one, so the length test only applies once the list is clearly a list.
  return !(words.length > 18 && stop < 0.12);
}

function quoteSentences(text) {
  return norm(text)
    .split(SENTENCE_END)
    .map((sentence) => sentence.trim().replace(/^["'»]+/, "").trim())
    .filter((sentence) => isProse(sentence));
}

/** Every (post, sentence) pair a topic can cite, strongest post first. */
function quotePool(topic) {
  const rows = (topic?.evidence ?? [])
    .filter((row) => row && row.url)
    .sort((a, b) => (Number(b.engagement) || 0) - (Number(a.engagement) || 0));
  const pool = [];
  const seen = new Set();
  for (const row of rows) {
    for (const sentence of quoteSentences(row.excerpt || "")) {
      // Two posts can republish the same sentence; a card must not claim a
      // distinct quote that is the identical string.
      const key = sentence.toLowerCase().replace(/\s+/g, " ").trim();
      if (seen.has(key)) continue;
      seen.add(key);
      pool.push({ row, sentence });
    }
  }
  return pool;
}

/**
 * Every idea must be able to say where it comes from.
 *
 * The engine writes ideas without a provenance label, so 24 of 109 shipped with
 * no `source` at all, and no idea carried its own citation: the card borrowed
 * the topic's three links. Neither is a lie, but neither lets a reader check a
 * single claim. `source` is filled with the honest origin ("engine" for rows
 * the Python engine wrote, since it no longer records llm vs template), and
 * `source_url` points at the strongest cited post of the idea's own topic.
 */
/**
 * The single post a topic's cards are cited from.
 *
 * Reach picks the order, but a citation is the sentence an idea was written
 * from, so the strongest post that actually carries one wins: a high-engagement
 * post is sometimes a bare link, and quoting its empty excerpt made 13 cards
 * fail the citation gate on 2026-12-13. The gate below judges by this same
 * function, so the two can no longer disagree about which row is the source.
 */
function strongestEvidence(topic) {
  const items = (topic?.evidence ?? []).filter((row) => row && row.url);
  const byReach = items.sort((a, b) => (Number(b.engagement) || 0) - (Number(a.engagement) || 0));
  return byReach.find((row) => quoteSentences(row.excerpt || "").length > 0) ?? byReach[0] ?? null;
}

function backfillCitations(digest) {
  // One sentence per topic is not a citation per card: 94 cards on 2026-12-14
  // carried seven distinct quotes, so every card of a topic pointed at the same
  // sentence and the same post. `capToQuotes` keeps the card count within the
  // pool, and each card draws the next sentence, so no sentence is claimed twice.
  const pools = new Map();
  for (const topic of digest.topics ?? []) pools.set(topic.key, quotePool(topic));
  const taken = new Map();
  let labelled = 0;
  let linked = 0;
  let quoted = 0;
  let dated = 0;
  for (const idea of digest.ideas ?? []) {
    if (!idea.source) {
      idea.source = "engine";
      labelled += 1;
    }
    const pool = pools.get(idea.topic_key) ?? [];
    if (!pool.length) continue;
    const index = taken.get(idea.topic_key) ?? 0;
    taken.set(idea.topic_key, index + 1);
    const pick = pool[index % pool.length];
    const row = pick.row;
    if (idea.source_url !== row.url) {
      idea.source_url = row.url;
      linked += 1;
    }
    idea.source_platform = row.platform;
    idea.source_title = norm(row.title).slice(0, 160);
    if (norm(idea.source_quote) !== pick.sentence) quoted += 1;
    idea.source_quote = pick.sentence;
    if (row.published_at) {
      idea.source_published_at = row.published_at;
      dated += 1;
    }
  }
  if (labelled) console.log(`· labelled ${labelled} idea(s) with their origin`);
  if (linked) console.log(`· cited ${linked} idea(s) with a source post`);
  if (quoted) console.log(`· quoted ${quoted} idea(s) from the source text`);
  if (dated) console.log(`· dated ${dated} idea(s) from the source timestamp`);
  digest.stats = digest.stats ?? {};
  digest.stats.citations = {
    ideas: (digest.ideas ?? []).length,
    with_url: (digest.ideas ?? []).filter((idea) => /^https?:\/\//.test(idea.source_url || "")).length,
    with_quote: (digest.ideas ?? []).filter((idea) => isProse(idea.source_quote)).length,
    with_date: (digest.ideas ?? []).filter((idea) => Boolean(idea.source_published_at)).length,
    distinct_quotes: new Set(
      (digest.ideas ?? []).map((idea) => norm(idea.source_quote)).filter(Boolean)
    ).size,
    distinct_urls: new Set((digest.ideas ?? []).map((idea) => idea.source_url).filter(Boolean)).size,
    topics_multi_platform: (digest.topics ?? []).filter(
      (topic) => new Set((topic.evidence ?? []).map((row) => row.platform).filter(Boolean)).size >= 2
    ).length,
  };
}

/**
 * A citation that only names a post is not checkable; the reader still has to
 * guess which sentence the idea came from and when it was written. This gate
 * keeps a run from replacing a fully quoted digest with bare titles, the same
 * way assertQuality keeps templates out. It only judges ideas whose topic has
 * an excerpt and a timestamp to give: old data must not fail forever.
 */
function assertCitations(digest) {
  const ideas = digest.ideas ?? [];
  const stats = digest.stats?.citations ?? {};
  if (!ideas.length) return;
  // The row is chosen by the same function that fills the citation, so an idea
  // cannot be quoted from one post and judged against another.
  const missing = ideas.filter((idea) => !/^https?:\/\//.test(idea.source_url || ""));
  if (missing.length) {
    throw new Error(
      `refusing to publish: ${missing.length}/${ideas.length} ideas have no absolute source URL`
    );
  }
  // Only a card whose own topic carries text can be blamed for missing it. On
  // 2026-12-13 one topic had a single bare-link post, so its 13 cards could not
  // quote anything and the gate went red over text the source never had.
  const quotable = new Set(
    (digest.topics ?? []).filter((topic) => quotePool(topic).length > 0).map((topic) => topic.key)
  );
  const judged = ideas.filter((idea) => quotable.has(idea.topic_key));
  const noQuote = judged.filter((idea) => !isProse(idea.source_quote));
  if (noQuote.length) {
    throw new Error(
      `refusing to publish: ${noQuote.length}/${judged.length} quoted-capable ideas cite no ` +
        `source excerpt (stats ${JSON.stringify(stats)})`
    );
  }
  // A half-quote is worse than none: it looks checkable and says nothing. The
  // app's citation test reads the snapshot the same way, and this is where a
  // run must stop instead of handing that test a red card.
  const shallow = ideas.filter((idea) => {
    const quote = norm(idea.source_quote);
    return quote.length > 0 && quote.length < MIN_QUOTE;
  });
  if (shallow.length) {
    throw new Error(
      `refusing to publish: ${shallow.length}/${ideas.length} ideas quote less than ` +
        `${MIN_QUOTE} characters (${shallow.map((idea) => idea.id).slice(0, 5).join(", ")})`
    );
  }
}


async function main() {
  if (process.argv.includes("--selftest")) {
    // Runs the exact production call, once, and prints nothing secret. The
    // cloud job runs this before it builds a digest so a dead route fails the
    // run instead of silently publishing template ideas.
    const target = new URL(ENDPOINT);
    const reply = await chat(
      [
        { role: "system", content: "Reply with a single JSON object. No markdown, no prose." },
        { role: "user", content: 'Return only: {"ok":true,"word":"آماده"}' },
      ],
      0,
      // A 502 from the provider is transient; one bare attempt killed the whole
      // 2026-12-15 publish (the digest has already shipped to Pages and Vercel
      // stayed a day behind). Three tries still fail a dead route.
      3
    );
    const persian = (reply.match(/[\u0600-\u06FF]/g) || []).length;
    console.log(
      `selftest route=${target.host}${target.pathname} model=${MODEL} key=${API_KEY ? "set" : "missing"} chars=${reply.length} persian=${persian} json=${firstJson(reply) ? "yes" : "no"}`
    );
    if (!reply.trim() || persian === 0) {
      console.error("selftest failed: the model answered without Persian text");
      process.exit(1);
    }
    return;
  }
  const digest = JSON.parse(await readFile(DATA, "utf8"));
  const repaired = dedupeHooks(digest);
  if (repaired) console.log(`· repaired ${repaired} duplicate hook(s)`);
  const rescored = rescoreConfidence(digest);
  if (rescored) console.log(`· rescored ${rescored} confidence label(s)`);
  const rewrote = diversifyWhy(digest);
  if (rewrote) console.log(`· rewrote ${rewrote} repeated reason(s)`);
  if (process.argv.includes("--dedupe-only")) {
    // Repair runs use the same citation rule as a publish: an uncitable topic
    // cannot keep cards that would have no source URL.
    const bad = (digest.topics ?? []).filter((topic) => quotePool(topic).length === 0);
    if (bad.length && bad.length < (digest.topics ?? []).length) {
      const keys = new Set(bad.map((topic) => topic.key));
      digest.topics = (digest.topics ?? []).filter((topic) => !keys.has(topic.key));
      digest.ideas = (digest.ideas ?? []).filter((idea) => !keys.has(idea.topic_key));
      console.log(`· dropped ${keys.size} uncitable topic(s): ${[...keys].join(", ")}`);
    }
    publish(digest);
    await writeFile(DATA, JSON.stringify(digest, null, 1) + "\n", "utf8");
    console.log(`Wrote ${digest.ideas.length} ideas to ${DATA}`);
    return;
  }
  const limitArg = process.argv.indexOf("--limit");
  const limit = limitArg > 0 ? Number(process.argv[limitArg + 1]) : 0;
  const citable = (topic) => quotePool(topic).length > 0;
  let topics = (digest.topics ?? []).slice(0, limit || undefined);
  // A Google Trends row is a search term, not a post, so no card on such a
  // topic can be cited: thirteen of them shipped with an empty citation block
  // on 2026-12-13. Drop the topic and its ideas, unless that would leave a
  // demo too thin to render.
  const unwanted = topics.filter((topic) => !citable(topic));
  // Drop every uncitable topic as soon as one citable topic remains; keep them
  // only when the whole digest is an offline demo. Keeping a mix published
  // seven cards without a source URL on 2026-12-20 and failed CI's citation
  // test on the snapshot the job had just pushed.
  if (unwanted.length && unwanted.length < topics.length) {
    const keys = new Set(unwanted.map((topic) => topic.key));
    digest.topics = (digest.topics ?? []).filter((topic) => !keys.has(topic.key));
    digest.ideas = (digest.ideas ?? []).filter((idea) => !keys.has(idea.topic_key));
    topics = topics.filter((topic) => !keys.has(topic.key));
    console.log(`· dropped ${keys.size} topic(s) with no quotable post: ${[...keys].join(", ")}`);
  }
  // Name the unnamed topics before any card is written: a prompt that still
  // carries «موضوع داغ امروز · ۴» produced a hook quoting that placeholder.
  const named = await nameTopics(digest);
  if (named) console.log(`· named ${named} topic(s) with the model`);
  let nextId = Math.max(0, ...(digest.ideas ?? []).map((idea) => Number(idea.id) || 0)) + 1;
  const added = [];

  const faNames = new Map(topics.map((topic) => [topic.key, topicFa(topic)]));
  const results = await pool(
    topics,
    async (topic) => {
      const faName = faNames.get(topic.key);
      const signal = `${topic.post_count ?? 0} پست از ${(topic.platforms ?? []).length} منبع؛ همین موضوع در چند پلتفرم همزمان دیده شد.`;
      console.log(`· ${faName}`);
      const mine = (digest.ideas ?? []).filter((idea) => idea.topic_key === topic.key);
      const rows = await expandTopic(topic, mine, signal);
      console.log(`  + ${rows.length} ideas`);
      await new Promise((resolve) => setTimeout(resolve, 1500));
      return { topic, rows };
    },
    1
  );

  let rewritten = 0;
  for (const { topic, rows } of results) {
    for (const row of rows) {
      // An engine card is replaced in place: the slot already exists, the model
      // only wrote a hook that actually read the evidence.
      if (row.rewriteId) {
        const target = (digest.ideas ?? []).find((idea) => idea.id === row.rewriteId);
        if (target) {
          target.hook = row.hook;
          target.angle = row.angle;
          target.why = row.why;
          target.source = "llm";
          target.confidence = row.confidence;
          if (row.title) target.title = row.title;
          rewritten += 1;
          continue;
        }
      }
      const idea = {
        topic_key: topic.key,
        topic_fa: topic.fa || topic.label,
        topic: topic.label,
        platform: row.platform,
        format: row.format,
        hook: row.hook,
        angle: row.angle,
        why: row.why,
        title: row.title || cardTitle(row, topic) || faNames.get(topic.key),
        score: topic.score,
        confidence: row.confidence,
        source: row.source,
        language: row.language,
        sources: row.sources,
        id: nextId++,
      };
      added.push(idea);
    }
  }

  if (rewritten) console.log(`· rewrote ${rewritten} engine card(s) with the model`);
  const ideas = [...(digest.ideas ?? [])];
  const seen = new Set(ideas.map((idea) => `${idea.topic_key}|${idea.platform}|${idea.format}`));
  for (const idea of added) {
    const key = `${idea.topic_key}|${idea.platform}|${idea.format}`;
    if (seen.has(key)) continue;
    seen.add(key);
    ideas.push(idea);
  }
  // A digest missing a channel is a hole the reader sees, not a detail: fill it
  // with a model-written card, or rewrite one card onto that channel when every
  // quote pool is already spent.
  const cover = await coverPlatforms(topics, ideas);
  for (const card of cover.replaces) {
    const target = ideas.find((idea) => idea.id === card.id);
    if (!target) continue;
    target.platform = card.platform;
    target.format = card.format;
    target.hook = card.hook;
    target.angle = card.angle;
    target.why = card.why;
    target.source = "llm";
  }
  for (const idea of cover.adds) {
    const key = `${idea.topic_key}|${idea.platform}|${idea.format}`;
    if (seen.has(key)) continue;
    seen.add(key);
    ideas.push({ ...idea, id: nextId++ });
  }

  digest.ideas = ideas;
  digest.stats = { ...(digest.stats ?? {}), ideas: ideas.length };
  digest.engine = { ...(digest.engine ?? {}), ideas_backend: "llm+expanded" };
  // The fresh rows still carry the placeholder label from expandTopic.
  rescoreConfidence(digest);
  diversifyWhy(digest);
  publish(digest);
  await writeFile(DATA, JSON.stringify(digest, null, 1) + "\n", "utf8");
  console.log(`\nWrote ${ideas.length} ideas (${added.length} new) to ${DATA}`);
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
