/* رادار — دادهٔ زندهٔ /api، زاویه‌های مدل، ترجمهٔ کش‌شده */

let D = null;
let AI = { topics: [], translations: {} };
let HEALTH = { version: "", ok: false };
const FA = "۰۱۲۳۴۵۶۷۸۹";
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];

const SOURCES = {
  x: { fa: "ایکس", en: "X", icon: "feed_x.svg", group: "شبکه‌ها", hue: "--p-x" },
  linkedin: { fa: "لینکدین", en: "LinkedIn", icon: "feed_linkedin.svg", group: "شبکه‌ها", hue: "--p-linkedin" },
  instagram: { fa: "اینستاگرام", en: "Instagram", icon: "feed_instagram.svg", group: "شبکه‌ها", hue: "--p-instagram" },
  telegram: { fa: "تلگرام", en: "Telegram", icon: "feed_telegram.svg", group: "شبکه‌ها", hue: "--p-telegram" },
  youtube: { fa: "یوتیوب", en: "YouTube", icon: "feed_youtube.svg", group: "شبکه‌ها", hue: "--p-youtube" },
  reddit: { fa: "ردیت", en: "Reddit", icon: "feed_reddit.svg", group: "انجمن‌ها", hue: "--p-reddit" },
  hackernews: { fa: "هکریوز", en: "Hacker News", icon: "feed_hackernews.svg", group: "انجمن‌ها", hue: "--p-hackernews" },
  github: { fa: "گیت‌هاب", en: "GitHub", icon: "feed_github.svg", group: "فنی", hue: "--p-github" },
  rss: { fa: "آر‌اس‌اس", en: "RSS", icon: "feed_rss.svg", group: "فنی", hue: "--p-rss" },
  google_news: { fa: "گوگل‌نیوز", en: "Google News", icon: "feed_google_news.svg", group: "خبری", hue: "--p-google_news" },
  google_trends: { fa: "ترندز", en: "Trends", icon: "feed_google_trends.svg", group: "خبری", hue: "--p-google_trends" },
};

const FORMAT = {
  thread: "رشته", contrarian: "خلاف جریان", teardown: "تشریح", checklist: "چک‌لیست",
  prediction: "پیش‌بینی", story: "داستان", list: "فهرست", casestudy: "مطالعه موردی",
  myth: "باور رایج", carousel: "کاروسل", reel: "ریل", quote: "نقل‌قول",
  analysis: "تحلیل", roundup: "جمع‌بندی", post: "پست",
};
const STANCE = { analytical: "تحلیلی", practical: "عملی", personal: "روایی" };
const STATUS = {
  healthy: ["سالم", "ok"], degraded: ["کند", "warn"], empty: ["اجرای قدیمی", "warn"],
  blocked: ["مسدود", "warn"], unknown: ["نامشخص", ""], disabled: ["خاموش", ""],
};
const ALIAS = { x: "x_public", linkedin: "linkedin_public", instagram: "instagram_public" };
const STATUS_ORDER = ["healthy", "degraded", "empty", "blocked", "unknown", "disabled"];
const ALIAS_ICON = { x: "x", linkedin: "linkedin", instagram: "instagram" };

const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
};
const esc = (v) => String(v ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const fa = (v) => String(v).replace(/\d/g, (d) => FA[+d]).replace(/,/g, "٬");
const num = (v) => fa(Math.round(Number(v) || 0).toLocaleString("en-US"));
const icon = (name) => `<span class="ico" style="--icon:url('./icons/${name}')" aria-hidden="true"></span>`;

function count(v) {
  const n = Math.round(Number(v) || 0);
  if (n >= 1e6) return fa((n / 1e6).toFixed(n >= 1e7 ? 0 : 1).replace(".", "٫")) + " میلیون";
  if (n >= 1e3) return fa((n / 1e3).toFixed(n >= 1e4 ? 0 : 1).replace(".", "٫")) + " هزار";
  return fa(n);
}
function ago(h) {
  const v = Number(h) || 0;
  if (v < 1) return "همین حالا";
  if (v < 24) return fa(Math.round(v)) + " ساعت پیش";
  const d = Math.round(v / 24);
  return d === 1 ? "دیروز" : fa(d) + " روز پیش";
}
function metricText(m) {
  m = m || {};
  const v = m.views || m.likes || m.score || m.stars || m.votes || m.engagement || 0;
  if (!v) return "";
  const label = m.views ? "بازدید" : m.likes ? "لایک" : m.stars ? "ستاره" : m.votes ? "رأی" : "تعامل";
  return `${label} ${count(v)}`;
}
function healthFor(key) {
  const rows = [key, ALIAS[key]]
    .filter(Boolean)
    .map((n) => (D.digest.sources || []).find((s) => s.key === n))
    .filter(Boolean)
    .sort((a, b) => STATUS_ORDER.indexOf(a.status) - STATUS_ORDER.indexOf(b.status));
  return rows[0] || { status: "unknown" };
}
function statusOf(key) {
  const row = healthFor(key);
  // A feed can answer 200 while its newest post is months old. Say "stale"
  // instead of "healthy" when freshness is known and bad.
  if (row.status === "healthy" && row.fresh === false) return ["کهنه", "warn"];
  return STATUS[row.status] || [row.status, ""];
}
// Translation cache key: URL alone collides for feeds that share one URL
// (Google Trends), which showed one trend's translation on every entry.
const itemKey = (i) => String(i.url || "") + "#" + String(i.text || "").slice(0, 48);

/* Translations survive a reload. Without this, every visit re-bought the same
   three model calls per feed from a keyless queue that answers 402 under load. */
const TR_KEY = "radar-translations-v1";
function readTranslationCache() {
  try {
    const value = JSON.parse(localStorage.getItem(TR_KEY) || "{}");
    return value && typeof value === "object" ? value : {};
  } catch {
    return {};
  }
}
function writeTranslationCache(key, value) {
  const rows = readTranslationCache();
  rows[key] = value;
  try {
    localStorage.setItem(TR_KEY, JSON.stringify(rows));
  } catch {}
}
function avatar(name) {
  const clean = String(name || "?").replace(/[^\p{L}\p{N} ]/gu, " ").trim();
  const parts = clean.split(/\s+/).filter(Boolean);
  const ini = parts.length > 1 ? parts[0][0] + parts[1][0] : clean.slice(0, 2);
  return esc(ini.toUpperCase());
}
function topicByKey(key) {
  return (D.digest.topics || []).find((t) => t.key === key) || null;
}
function curatedFor(topic) {
  if (!topic) return null;
  const list = AI.topics || [];
  const exact =
    list.find((x) => x.key === topic.key) ||
    list.find((x) => x.label && x.label === topic.label);
  if (exact) return exact;
  // A re-keyed topic still describes the same story: match on the shared
  // keywords so the hand-written angles survive a new run instead of being
  // replaced by the generic engine fallback for every topic.
  const words = new Set((topic.keywords || []).map((w) => String(w).toLowerCase()));
  if (!words.size) return null;
  let best = null;
  let bestScore = 0;
  for (const candidate of list) {
    const other = new Set((candidate.keywords || []).map((w) => String(w).toLowerCase()));
    if (!other.size) continue;
    const shared = [...words].filter((w) => other.has(w)).length;
    const score = shared / Math.max(1, Math.min(words.size, other.size));
    if (shared >= 2 && score > bestScore) {
      best = candidate;
      bestScore = score;
    }
  }
  return bestScore >= 0.5 ? best : null;
}
function faTitle(topic) {
  const curated = curatedFor(topic);
  return (curated && curated.fa) || (topic && (topic.fa || topic.label)) || "";
}
function anglesFor(topicKey) {
  const topic = topicByKey(topicKey);
  const curated = curatedFor(topic);
  const digestIdeas = (D.digest.ideas || []).filter((i) => i.topic_key === topicKey);
  let list;
  if (curated && curated.angles && curated.angles.length) {
    // A curated angle has no database id; pair it with the engine idea at the
    // same position so a thumb can point at a real row.
    list = curated.angles.map((a, i) => ({ ...a, id: digestIdeas[i]?.id ?? null }));
  } else {
    // No hand-written angle for this topic: use what the engine produced, so a
    // fresh run still opens the studio instead of an empty screen.
    const stances = ["analytical", "practical", "personal"];
    const heat = topic ? Math.max(30, Math.round(topic.score)) : 50;
    list = digestIdeas.map((row, i) => ({
      id: row.id ?? null,
      hook: row.hook,
      angle: row.angle,
      why_now: row.why,
      platform: row.platform,
      format: row.format,
      stance: stances[i % stances.length],
      heat,
    }));
  }
  return padAngles(list, topic);
}

// The screen says "three angles"; a run that produced two must not show an empty
// third tab or repeat the first. This frame is an instruction, not a claim.
function padAngles(list, topic) {
  const out = [...list];
  const has = (stance) => out.some((a) => a.stance === stance);
  if (!has("personal") && out.length < 3) {
    out.push({
      id: null,
      hook: topic ? `تجربه‌ی من با «${faTitle(topic)}»: یک تصمیم و هزینه‌اش` : "تجربه‌ی من",
      angle:
        "از زاویهٔ شخصی بنویس: چه تصمیمی گرفتی، چه چیزی از دست دادی و اگر برگردی چه می‌کنی. یک عدد و یک پیامد کافی است.",
      why_now: "روایت شخصی با هزینهٔ واقعی، در هر سه پلتفرم بهتر از تحلیل خشک دیده می‌شود.",
      platform: out[0]?.platform || "x",
      format: "story",
      stance: "personal",
      heat: out[0]?.heat || 40,
    });
  }
  return out;
}
function prettyHook(topic, fallback) {
  const a = anglesFor(topic && topic.key);
  return a.length ? a[0].hook : fallback;
}

const state = {
  tab: "today",
  ideaTab: {},
  src: null,
  platform: "x",
  tone: "analytic",
  length: "long",
  seed: 0,
  filter: "",
};

/* ---------------- routing ---------------- */

function parseHash() {
  const raw = (location.hash || "").replace(/^#/, "");
  if (raw.startsWith("feed/") && SOURCES[raw.slice(5)]) return { tab: "feeds", feed: raw.slice(5) };
  if (["today", "ideas", "feeds", "studio", "settings"].includes(raw)) return { tab: raw };
  return { tab: "today" };
}
function go(hash) {
  if (location.hash === "#" + hash) render();
  else location.hash = hash;
}

/* ---------------- dock ---------------- */

const DOCK = [
  { view: "today", label: "امروز", icon: "radar.svg" },
  { view: "ideas", label: "زاویه‌ها", icon: "spark.svg" },
  { view: "feeds", label: "منابع", icon: "grid.svg" },
  { view: "studio", label: "استودیو", icon: "pen.svg" },
  { view: "settings", label: "تنظیمات", icon: "sliders.svg" },
];

function buildDock() {
  const box = $("#dock");
  box.innerHTML = "";
  DOCK.forEach((it) => {
    const b = el("button");
    b.dataset.view = it.view;
    b.innerHTML = `${icon(it.icon)}<span>${it.label}</span>`;
    b.addEventListener("click", () => go(it.view));
    box.appendChild(b);
  });
  const pill = el("i", "dock-pill");
  pill.id = "dock-pill";
  pill.setAttribute("aria-hidden", "true");
  box.appendChild(pill);
  movePill();
  requestAnimationFrame(() => box.closest(".dock")?.classList.add("ready"));
}
function movePill() {
  const pill = $("#dock-pill");
  const wrap = $("#dock");
  const on = $("#dock button.on");
  if (!pill || !wrap || !on) return;
  const a = on.getBoundingClientRect();
  const b = wrap.getBoundingClientRect();
  pill.style.width = `${a.width}px`;
  pill.style.left = `${a.left - b.left}px`;
}

/* ---------------- motion ---------------- */

const REDUCED_MOTION = Boolean(
  window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches
);
let revealObserver = null;
const REVEAL_SELECTOR = [
  ".masthead",
  ".ticker",
  ".hero",
  ".stats > *",
  ".shead",
  ".pickcard",
  ".topics > .topic",
  ".angle-card",
  ".feedgrid > .tile",
  ".panel",
  ".outpanel",
  ".srccard",
  ".feed-title",
  ".post",
  ".sheet-row",
].join(",");

// Count from zero only for numbers a reader is meant to compare; the final
// value is written before the first frame so a failed animation is harmless.
function countUp(node) {
  const target = Number(node.dataset.count);
  if (!Number.isFinite(target)) return;
  const sep = node.dataset.sep === "1";
  const paint = (n) => (sep ? num(n) : fa(n));
  if (REDUCED_MOTION) {
    node.textContent = paint(target);
    return;
  }
  const dur = 900;
  const start = performance.now();
  const tick = (now) => {
    const p = Math.min(1, (now - start) / dur);
    const eased = 1 - Math.pow(1 - p, 3);
    node.textContent = paint(Math.round(target * eased));
    if (p < 1) requestAnimationFrame(tick);
    else node.textContent = paint(target);
  };
  node.textContent = paint(0);
  requestAnimationFrame(tick);
}

function animateIn(root) {
  if (REDUCED_MOTION) return;
  const nodes = $$(REVEAL_SELECTOR, root);
  nodes.forEach((node, i) => {
    node.classList.add("reveal");
    node.style.setProperty("--d", `${Math.min(i, 12) * 42}ms`);
  });
  if (!("IntersectionObserver" in window)) {
    nodes.forEach((node) => node.classList.add("in"));
  } else {
    if (!revealObserver) {
      revealObserver = new IntersectionObserver(
        (entries) => {
          entries.forEach((entry) => {
            if (!entry.isIntersecting) return;
            entry.target.classList.add("in");
            revealObserver.unobserve(entry.target);
          });
        },
        { rootMargin: "0px 0px -6% 0px", threshold: 0.08 }
      );
    }
    nodes.forEach((node) => revealObserver.observe(node));
    // Safety net: an observer that is delayed (long task, throttled tab) left
    // the first screen blank. Reveal whatever is already in view after 1.2s.
    setTimeout(() => {
      nodes.forEach((node) => {
        const box = node.getBoundingClientRect();
        if (box.top < innerHeight && box.bottom > 0) node.classList.add("in");
      });
    }, 1200);
  }
  $$("[data-count]", root).forEach(countUp);
}

/* ---------------- render ---------------- */

function render() {
  const route = parseHash();
  state.tab = route.tab;
  $$("#dock button").forEach((b) => {
    const on = b.dataset.view === route.tab;
    b.classList.toggle("on", on);
    if (on) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  });
  const view = $("#view");
  view.innerHTML = "";
  if (route.feed) renderFeed(view, route.feed);
  else if (route.tab === "ideas") renderIdeas(view);
  else if (route.tab === "feeds") renderFeeds(view);
  else if (route.tab === "studio") renderStudio(view);
  else if (route.tab === "settings") renderSettings(view);
  else renderToday(view);
  window.scrollTo({ top: 0, behavior: REDUCED_MOTION ? "auto" : "smooth" });
  requestAnimationFrame(() => {
    view.classList.remove("enter");
    void view.offsetWidth;
    view.classList.add("enter");
    animateIn(view);
    movePill();
  });
}

/* ---------------- shared bits ---------------- */

function masthead(kicker, title, deck) {
  return `<div class="masthead">
    <div class="kicker"><b>${esc(kicker)}</b></div>
    <h1 class="display">${title}</h1>
    <p class="deck">${deck}</p>
  </div>`;
}
function section(persian, english, side) {
  return `<div class="shead"><h2>${persian} <i>${english}</i></h2><span class="side">${side || ""}</span></div>`;
}
function heatBar(v) {
  return `<div class="heat"><span>کشش</span><i style="--w:${Math.max(6, Math.min(100, v))}%"></i><b>${fa(v)}</b></div>`;
}
function ticker() {
  const items = D.digest.topics
    .map((t) => {
      const label = String(t.fa || t.label).slice(0, 46);
      return `<span><b>${Math.round(t.score)}</b><em>${esc(label)}</em></span><i></i>`;
    })
    .join("");
  return `<div class="ticker" aria-hidden="true"><div class="tk">
    <div class="tk-set">${items}</div><div class="tk-set">${items}</div>
  </div></div>`;
}
function srcStack(t) {
  const seen = [...new Set((t.platforms || []).map((p) => ALIAS[p] || p))].filter((k) => SOURCES[k]);
  const shown = seen.slice(0, 3);
  const rest = seen.length - shown.length;
  return `<span class="stack">${shown
    .map((k) => `<span class="ic" style="--hue:var(${SOURCES[k].hue})">${icon(SOURCES[k].icon)}</span>`)
    .join("")}${rest > 0 ? `<span class="more">+${rest}</span>` : ""}</span>`;
}
function ageOf(key) {
  const row = healthFor(key);
  const hours = row.newest_age_hours;
  if (hours === null || hours === undefined) return "";
  if (hours < 1) return "الان";
  if (hours < 24) return `${fa(Math.round(hours))} ساعت`;
  return `${fa(Math.round(hours / 24))} روز`;
}
function sourceRail() {
  return Object.entries(SOURCES)
    .map(([key, meta]) => {
      const [label, tone] = statusOf(key);
      const age = ageOf(key);
      return `<button class="srccard" data-feed="${key}" style="--hue: var(${meta.hue})" title="${esc(label)}${age ? ` · تازه‌ترین ${age} پیش` : ""}">
        ${icon(meta.icon)}<b>${esc(meta.fa)}</b>
        <small><i class="st ${tone}"></i>${fa(D.counts[key] || 0)}${age ? ` · ${age}` : ""}</small>
      </button>`;
    })
    .join("");
}

/* One sentence that says how old the corpus is. A digest whose whole promise is
   "today" must be able to say when it was not built from today's posts. Older
   digests carry no `freshness` block, so the same numbers are derived from the
   per-source rows the client already has. */
function freshStats() {
  const block = D.digest.freshness;
  if (block && block.sources !== undefined) return block;
  const rows = D.digest.sources || [];
  if (!rows.length) return null;
  const ages = rows
    .map((row) => row.newest_age_hours)
    .filter((value) => value !== null && value !== undefined);
  return {
    sources: rows.length,
    fresh: rows.filter((row) => row.fresh).length,
    stale: rows.filter((row) => !row.fresh).length,
    degraded: rows.filter((row) => row.status === "degraded").length,
    blocked: rows.filter((row) => row.status === "blocked").length,
    newest_age_hours: ages.length ? Math.min(...ages) : null,
    oldest_age_hours: ages.length ? Math.max(...ages) : null,
  };
}
function freshLine() {
  const f = freshStats();
  if (!f) return "";
  const newest = f.newest_age_hours;
  const oldest = f.oldest_age_hours;
  const newestText =
    newest === null || newest === undefined
      ? ""
      : newest < 1
        ? "تازه‌ترین پست کمتر از یک ساعت پیش"
        : `تازه‌ترین پست ${fa(Math.round(newest))} ساعت پیش`;
  const oldestText =
    oldest === null || oldest === undefined || oldest < 24
      ? ""
      : `قدیمی‌ترین ${fa(Math.round(oldest / 24))} روز`;
  const count = `${fa(f.fresh || 0)} از ${fa(f.sources)} منبع تازه`;
  const bits = [count, newestText, oldestText].filter(Boolean);
  const stale = (f.fresh || 0) < (f.sources || 0) / 2;
  return `<p class="freshline${stale ? " thin" : ""}">${bits.map((bit) => `<span>${bit}</span>`).join("<i>·</i>")}</p>`;
}


/* ---------------- data layer ---------------- */

const CACHE_KEY = "radar-digest-v3";

function kickerOf() {
  const iso = (D && D.digest && D.digest.date) || "";
  const date = iso ? new Date(`${iso}T12:00:00Z`) : new Date();
  const days = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"];
  const months = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];
  if (Number.isNaN(date.getTime())) return "";
  return `${days[date.getUTCDay()]} · ${String(date.getUTCDate()).padStart(2, "0")} ${months[date.getUTCMonth()]} ${date.getUTCFullYear()}`;
}

async function api(path, options) {
  // Relative, so the same code works at "/" on the live server and under
  // "/<repo>/" on GitHub Pages.
  const url = String(path).replace(/^\//, "");
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...(options || {}),
  });
  let data = {};
  try {
    data = await res.json();
  } catch {
    data = {};
  }
  if (!res.ok || data.ok === false) {
    throw new Error(data.error || `HTTP ${res.status}`);
  }
  return data;
}

function cacheWrite(digest) {
  try {
    localStorage.setItem(CACHE_KEY, JSON.stringify(digest));
  } catch {}
}
function cacheRead() {
  try {
    const raw = localStorage.getItem(CACHE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

/* feedback loop: thumbs now, post numbers when the user has them.
   GitHub Pages has no writable backend, so both queues live in the browser
   until the user exports one file and imports it with `trendpilot feedback
   --file`. On the local server the thumb also goes straight to /api/rate. */
const RATE_KEY = "radar-ratings";
const PERF_KEY = "radar-performance";

function readQueue(key) {
  try {
    const value = JSON.parse(localStorage.getItem(key) || "{}");
    return value && typeof value === "object" ? value : {};
  } catch {
    return {};
  }
}
function writeQueue(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {}
}
const ratingKey = (idea) =>
  idea && idea.id ? `i${idea.id}` : `t:${idea?.topic_key || ""}:${idea?.format || ""}`;

function ratingOf(idea) {
  return readQueue(RATE_KEY)[ratingKey(idea)] || null;
}

async function rateIdea(idea, verdict, button) {
  const rows = readQueue(RATE_KEY);
  const key = ratingKey(idea);
  const current = rows[key];
  const removing = current && current.verdict === verdict;
  if (removing) {
    delete rows[key];
  } else {
    rows[key] = {
      idea_id: idea.id ?? null,
      topic_key: idea.topic_key || "",
      platform: idea.platform || "",
      format: idea.format || "",
      verdict,
      created_at: Math.floor(Date.now() / 1000),
    };
  }
  writeQueue(RATE_KEY, rows);
  if (button) {
    const group = button.closest(".rate");
    $$("button", group).forEach((b) => {
      const on = !removing && Number(b.dataset.verdict) === verdict;
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", on ? "true" : "false");
    });
  }
  toast(removing ? "بازخورد برداشته شد" : verdict > 0 ? "ثبت شد · کاربردی" : "ثبت شد · ضعیف");
  if (!isStatic()) {
    try {
      await api("/api/rate", { method: "POST", body: JSON.stringify(rows[key]) });
    } catch {}
  }
}

function isStatic() {
  return Boolean(HEALTH && HEALTH.run && HEALTH.run.static);
}

function feedbackCounts() {
  const ratings = Object.values(readQueue(RATE_KEY));
  const performance = Object.values(readQueue(PERF_KEY));
  return { ratings, performance };
}

function exportFeedback() {
  const { ratings, performance } = feedbackCounts();
  if (!ratings.length && !performance.length) {
    toast("هنوز بازخوردی ثبت نشده");
    return;
  }
  const payload = {
    exported_at: new Date().toISOString(),
    app: "radar-trendpilot",
    version: HEALTH.version || "",
    ratings,
    performance,
  };
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `radar-feedback-${new Date().toISOString().slice(0, 10)}.json`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  toast("فایل بازخورد ساخته شد");
}

function addPerformance(platform, impressions, likes, comments, shares) {
  const rows = readQueue(PERF_KEY);
  const stamp = Math.floor(Date.now() / 1000);
  rows[`p${stamp}`] = {
    platform,
    posted_at: stamp,
    impressions,
    likes,
    comments,
    shares,
    note: "ثبت از اپ",
  };
  writeQueue(PERF_KEY, rows);
  toast("عملکرد ثبت شد؛ با برون‌بری به سرور بفرست");
}

function buildModel(digest, counts, health) {
  D = {
    digest: {
      date: digest.date || "",
      day: digest.date_label || digest.date || "",
      stats: digest.stats || {},
      picks: digest.picks || [],
      ideas: digest.ideas || [],
      topics: digest.topics || [],
      sources: digest.sources || [],
      engine: digest.engine || {},
    },
    counts: counts || {},
    feeds: {},
  };
  HEALTH = health || { version: "", ok: false };
}

function setOnline(on) {
  const bar = $("#offline");
  if (!bar) return;
  bar.classList.toggle("show", !on);
}

function renderToday(view) {
  const st = D.digest.stats || {};
  const picks = D.digest.picks || [];
  const hero = picks[0];
  if (!hero) {
    view.innerHTML = `${masthead(kickerOf(), "هنوز چیزی برای امروز نیست", "داده‌ای ذخیره نشده است.")}<p class="note">اولین اجرا را با <code>python -m trendpilot digest</code> بساز.</p>`;
    return;
  }
  const heroTopic = D.digest.topics.find((t) => t.key === hero.topic_key);
  const heroAngles = anglesFor(hero.topic_key);
  const heroHook = heroAngles.length ? heroAngles[0].hook : hero.hook;
  const heroBody = heroAngles.length ? heroAngles[0].angle : hero.angle;
  const heroWhy = heroAngles.length ? heroAngles[0].why_now : hero.why;
  const heroEv = heroTopic && heroTopic.evidence && heroTopic.evidence[0];
  const src = SOURCES[hero.platform] || { fa: hero.platform };
  const heroConfidence = hero.confidence || D.digest.engine?.confidence || "";
  const confidenceFa =
    heroConfidence === "high" ? "بالا" : heroConfidence === "low" ? "کم" : "متوسط";

  const rail = picks
    .slice(1)
    .map((p, i) => {
      const a = anglesFor(p.topic_key);
      const hook = a.length ? a[0].hook : p.hook;
      // Name the topic: a hook alone looked detached from the story it answers.
      const label = p.topic_fa || faTitle(topicByKey(p.topic_key));
      return `<button class="pickcard" data-topic="${esc(p.topic_key)}" style="--hue: var(--p-${esc(p.platform)})">
        <span class="row1"><span class="rank">${String(i + 2).padStart(2, "0")}</span> · ${esc(SOURCES[p.platform]?.fa || p.platform)} · ${esc(FORMAT[p.format] || p.format)}</span>
        ${label ? `<span class="picked-topic">${esc(label)}</span>` : ""}
        <h3>${esc(hook)}</h3>
        <p class="why">${esc(a.length ? a[0].angle : p.angle)}</p>
        <div class="heat"><span>کشش</span><i style="--w:${Math.round(p.score)}%"></i><b>${fa(Math.round(p.score))}</b></div>
      </button>`;
    })
    .join("");

  const topics = D.digest.topics
    .map((t, i) => {
      const lift = Math.round(t.lift || 0);
      const hot = lift >= 2 && lift <= 20;
      const evCount = (t.evidence || []).length;
      const oldest = (t.evidence || []).reduce((m, e) => Math.max(m, e.age_hours || 0), 0);
      return `<li class="topic" data-topic="${esc(t.key)}">
        <span class="n">${String(i + 1).padStart(2, "0")}</span>
        <div>
          <h3>${esc(faTitle(t))}</h3>
          <div class="meta">
            <span class="chip">${fa(t.post_count ?? t.posts ?? 0)} پست</span>
            ${evCount ? `<span class="chip">${fa(evCount)} شاهد</span>` : ""}
            <span class="chip">${fa(t.platforms.length)} منبع</span>
            ${hot ? `<span class="chip hot">${fa(lift)}× جهش</span>` : ""}
            ${oldest >= 48 ? `<span class="chip age">${fa(Math.round(oldest / 24))} روز</span>` : ""}
          </div>
        </div>
        <div class="sc" style="--s:${Math.round(t.score)}">${fa(Math.round(t.score))}<small>از ۱۰۰</small></div>
      </li>`;
    })
    .join("");

  view.innerHTML = `
    ${masthead(
      kickerOf(),
      `‏<em>${fa(picks.length)}</em> روایت برای امروز`,
      `از ${num(st.items_window)} پست در ${fa(Object.keys(SOURCES).length)} منبع، این‌ها بیشترین کشش را دارند. انتخاب‌ها با مدل و بر اساس سیگنال واقعی ساخته شده‌اند.`
    )}
    ${ticker()}

    <section class="hero">
      <div class="hero-top">
        <span class="num">01</span>
        <span>انتخاب امروز</span>
        <span class="plat">${icon(src.icon || "radar.svg")}${esc(src.fa)} · ${esc(FORMAT[hero.format] || hero.format)}</span>
      </div>
      ${hero.topic_fa ? `<span class="picked-topic">${esc(hero.topic_fa)}</span>` : ""}
      <h2>${esc(heroHook)}</h2>
      <p class="angle">${esc(heroBody)}</p>
      <div class="hero-foot">
        <div class="ring" style="--v:${Math.round(hero.score)}"><div><b data-count="${Math.round(hero.score)}">۰</b><span>امتیاز</span></div></div>
        <div class="hero-meta">
          <span class="strong">اطمینان ${confidenceFa}</span>
          <span>${esc(heroWhy || "")}</span>
        </div>
      </div>
      <div class="hero-foot" style="border-top:0;padding-top:0;margin-top:10px">
        <div class="hero-meta"><span>${esc(heroEv ? heroEv.author + " · " + (SOURCES[heroEv.platform]?.fa || "") : "")}</span></div>
        <div class="hero-actions">
          <button class="btn ghost sm" data-open-src="${esc(hero.topic_key)}">منبع</button>
          <button class="btn accent" data-compose="${esc(hero.topic_key)}">ساخت متن</button>
        </div>
      </div>
    </section>

    <div class="stats">
      <div class="stat"><b data-count="${st.items_window || 0}" data-sep="1">۰</b><span>POSTS · پست</span></div>
      <div class="stat"><b data-count="${st.topics || 0}">۰</b><span>TOPICS · موضوع</span></div>
      <div class="stat"><b data-count="${st.ideas || 0}">۰</b><span>ANGLES · زاویه</span></div>
    </div>
    ${freshLine()}

    ${section("دو انتخاب دیگر", "MORE PICKS", "همه با زاویه‌ی مشخص")}
    <div class="rail">${rail}</div>

    ${section("موضوع‌های داغ", "TRENDING", `${fa(D.digest.topics.length)} موضوع`)}
    <ol class="topics">${topics}</ol>

    ${section("منابع زیر نظر", "LIVE SOURCES", `${fa(Object.keys(SOURCES).length)} منبع`)}
    <div class="srcline">${sourceRail()}</div>`;

  $$("[data-topic]", view).forEach((n) =>
    n.addEventListener("click", () => openStudioFor(n.dataset.topic))
  );
  $$("[data-compose]", view).forEach((n) =>
    n.addEventListener("click", () => openStudioFor(n.dataset.compose))
  );
  $$("[data-open-src]", view).forEach((n) =>
    n.addEventListener("click", () => {
      const t = D.digest.topics.find((x) => x.key === n.dataset.openSrc);
      if (t?.evidence?.[0]?.url) window.open(t.evidence[0].url, "_blank", "noopener");
    })
  );
  $$("[data-feed]", view).forEach((b) =>
    b.addEventListener("click", () => go("feed/" + b.dataset.feed))
  );
}

/* ---------------- ideas ---------------- */

function renderIdeas(view) {
  const topics = D.digest.topics;
  const cards = topics
    .map((t, i) => {
      const list = anglesFor(t.key);
      const tab = state.ideaTab[t.key] || 0;
      const a = list[tab];
      if (!a) return "";
      const stance = STANCE[a.stance] || "زاویه";
      const src = SOURCES[a.platform] || { fa: a.platform, en: "" };
      return `<article class="angle-card" data-card="${i}" style="--hue: var(--p-${esc(a.platform)})">
        <div class="angle-head">
          <span class="dot"></span>
          <span>${esc(src.fa)} · ${esc(FORMAT[a.format] || a.format)}</span>
          <span class="id">${fa(i + 1)}/${fa(topics.length)}</span>
        </div>
        <h2 class="angle-hook">${esc(a.hook)}</h2>
        <div class="angle-tabs">
          ${list
            .map(
              (x, k) =>
                `<button data-tab="${k}" class="${k === tab ? "on" : ""}">${STANCE[x.stance] || "زاویه"}</button>`
            )
            .join("")}
        </div>
        <p class="angle-body">${esc(a.angle)}</p>
        <p class="whyline"><b>چرا الان؟</b> ${esc(a.why_now)}</p>
        <div class="angle-foot">
          <div class="heat"><span>کشش</span><i style="--w:${a.heat}%"></i><b>${fa(a.heat)}</b></div>
          <button class="btn accent" data-use="${esc(t.key)}">ساخت متن</button>
        </div>
        <div class="rate" role="group" aria-label="این ایده چیست؟">
          <button class="thumb${ratingOf(a)?.verdict === 1 ? " on" : ""}" data-verdict="1" aria-pressed="${
            ratingOf(a)?.verdict === 1
          }">کاربردی</button>
          <button class="thumb${ratingOf(a)?.verdict === -1 ? " on" : ""}" data-verdict="-1" aria-pressed="${
            ratingOf(a)?.verdict === -1
          }">ضعیف</button>
        </div>
      </article>`;
    })
    .join("");

  view.innerHTML = `
    ${masthead(
      "ANGLES · ZAVIYE",
      `برای هر موضوع، <em>سه</em> زاویه`,
      "هر موضوع سه مسیر متفاوت دارد: تحلیلی، عملی و روایی. یکی را انتخاب کن و متن را از همان‌جا بساز."
    )}
    ${section("امروز", "TODAY'S ANGLES", `${fa(topics.length)} موضوع × ۳`)}
    <div>${cards}</div>`;

  $$("[data-card]", view).forEach((card) => {
    const i = Number(card.dataset.card);
    const t = topics[i];
    $$("[data-tab]", card).forEach((b) =>
      b.addEventListener("click", () => {
        state.ideaTab[t.key] = Number(b.dataset.tab);
        render();
      })
    );
    const use = card.querySelector("[data-use]");
    use.addEventListener("click", () => openStudioFor(t.key, state.ideaTab[t.key] || 0));
    const angle = anglesFor(t.key)[state.ideaTab[t.key] || 0];
    $$("[data-verdict]", card).forEach((b) =>
      b.addEventListener("click", () =>
        rateIdea(
          { ...angle, topic_key: t.key },
          Number(b.dataset.verdict),
          b
        )
      )
    );
  });
}

/* ---------------- feeds ---------------- */

function renderFeeds(view) {
  const groups = {};
  Object.entries(SOURCES).forEach(([key, meta]) => {
    (groups[meta.group] = groups[meta.group] || []).push([key, meta]);
  });
  const total = Object.values(D.counts).reduce((a, b) => a + b, 0);

  const blocks = Object.entries(groups)
    .map(
      ([name, rows]) => `
      ${section(name, name === "شبکه‌ها" ? "SOCIAL" : name === "انجمن‌ها" ? "FORUMS" : name === "فنی" ? "DEV" : "NEWS", `${fa(rows.length)} منبع`)}
      <div class="feedgrid">${rows
        .map(([key, meta]) => {
          const [label, tone] = statusOf(key);
          return `<button class="tile" data-feed="${key}" style="--hue: var(${meta.hue})">
            ${icon(meta.icon)}
            <b>${esc(meta.fa)}</b>
            <small><span class="st ${tone}"></span>${esc(label)} · ${fa(D.counts[key] || 0)} پست</small>
          </button>`;
        })
        .join("")}</div>`
    )
    .join("");

  view.innerHTML = `
    ${masthead("SOURCES · MANABE", `۱۱ منبع، <em>یک</em> رادار`, `${num(total)} پست ذخیره‌شده. هر منبع را باز کن و پست‌هایش را دوزبانه بخوان.`)}
    ${blocks}`;

  $$("[data-feed]", view).forEach((b) =>
    b.addEventListener("click", () => go("feed/" + b.dataset.feed))
  );
}

function renderFeed(view, key) {
  const meta = SOURCES[key];
  const [label, tone] = statusOf(key);
  const count = D.counts[key] || 0;
  const age = healthFor(key).newest_age_hours;

  view.innerHTML = `
    <div class="feed-title" style="--hue: var(${meta.hue})">
      <span class="badge">${icon(meta.icon)}</span>
      <div>
        <h2>${esc(meta.fa)}</h2>
        <p id="feed-meta"><span class="st ${tone}"></span>${esc(label)} · ${fa(count)} پست${
          typeof age === "number" ? ` · تازه‌ترین ${fa(age < 1 ? "کمتر از ۱" : Math.round(age))} ساعت پیش` : ""
        }</p>
      </div>
      <button class="icobtn" data-back aria-label="بازگشت" style="margin-inline-start:auto">
        <span class="ico" style="--icon:url('./icons/close.svg')"></span>
      </button>
    </div>
    <div id="posts"><div class="skel"></div><div class="skel"></div><div class="skel"></div></div>`;

  view.querySelector("[data-back]").addEventListener("click", () => go("feeds"));
  const box = $("#posts", view);

  loadFeed(key)
    .then((items) => paintPosts(box, items, key, meta))
    .catch((err) => {
      box.innerHTML = `<p class="note">این منبع باز نشد: ${esc(err.message)}</p>`;
    });
}

async function loadFeed(key) {
  if (D.feeds[key]) return D.feeds[key];
  const data = await api(`/api/feed/${key}?limit=40`);
  D.feeds[key] = data.items || [];
  if (typeof data.count === "number") D.counts[key] = data.count;
  return D.feeds[key];
}

function translationOf(item) {
  const cached = AI.translations[itemKey(item)];
  if (cached) return typeof cached === "string" ? cached : cached.fa || "";
  return item.tr || "";
}

function paintPosts(box, items, key, meta) {
  box.innerHTML = "";
  if (!items.length) {
    box.innerHTML = `<p class="note">در این پنجره چیزی از این منبع ذخیره نشده است.</p>`;
    return;
  }
  const translated = items.filter((i) => translationOf(i)).length;
  const metaLine = $("#feed-meta");
  if (metaLine && translated) {
    metaLine.insertAdjacentHTML("beforeend", ` · ${fa(translated)} ترجمه`);
  }
  const pending = [];

  items.forEach((item) => {
    const text = String(item.text || "").replace(/\s*\[(removed|deleted)\]\s*$/gi, "").trim();
    const tr = translationOf(item);
    const post = el("article", "post");
    post.style.setProperty("--hue", `var(${meta.hue})`);
    post.innerHTML = `
      <div class="post-head">
        <span class="avatar">${avatar(item.author || meta.en)}</span>
        <div class="who"><b>${esc(item.author || meta.fa)}</b><span>${ago(item.age)} · ${esc(meta.fa)}</span></div>
        <span class="lang">${item.fa ? "FA" : "EN"}</span>
      </div>
      <p class="post-text" dir="${item.fa ? "rtl" : "ltr"}">${esc(text)}</p>
      ${
        tr && !item.fa
          ? `<div class="trad"><span class="tl">ترجمه · FA</span><p>${esc(tr)}</p></div>`
          : ""
      }
      <div class="post-foot">
        <button class="linkbtn" data-compose>ساخت متن <span aria-hidden="true">←</span></button>
        ${!tr && !item.fa ? `<button class="linkbtn trbtn" data-tr>ترجمه</button>` : ""}
        ${item.url ? `<a class="src" href="${esc(item.url)}" target="_blank" rel="noopener">منبع اصلی</a>` : ""}
        <span class="metric" dir="rtl">${esc(metricText(item.metrics))}</span>
      </div>`;
    post.querySelector(".post-text").addEventListener("click", (e) => e.currentTarget.classList.toggle("open"));

    const trBtn = post.querySelector("[data-tr]");
    if (trBtn) {
      const job = () => translatePost(post, item, meta, trBtn);
      trBtn.addEventListener("click", () => {
        job().catch((err) => toast(`ترجمه نشد · ${String(err.message).slice(0, 40)}`));
      });
      // The first few posts of an English feed translate themselves, so the
      // screen is bilingual without a tap. A failure just leaves the button.
      if (pending.length < 2 && item.url && HEALTH.llm) pending.push(job);
    }

    post.querySelector("[data-compose]").addEventListener("click", () => {
      state.src = {
        key: "post",
        angleIndex: 0,
        label: `${item.author || meta.fa} · ${meta.fa}`,
        hook: text.slice(0, 110),
        angle: text,
        why: metricText(item.metrics),
        platform: key,
        topicKey: null,
        quote: text,
        author: item.author || meta.fa,
        url: item.url,
      };
      state.platform = key;
      go("studio");
    });
    box.appendChild(post);
  });
  if (pending.length) queueTranslations(pending);
}

async function translatePost(post, item, meta, button) {
  if (!post.isConnected) return;
  button.disabled = true;
  button.textContent = "…";
  let out = null;
  // Static hosting answers /api/translate with 405. Asking first wasted a round
  // trip and logged a console error on every single translation.
  if (!isStatic()) {
    try {
      out = await api("/api/translate", {
        method: "POST",
        body: JSON.stringify({ url: item.url, text: item.text, source: meta.en }),
      });
      if (!out.fa) out = null;
    } catch {
      out = null;
    }
  }
  if (!out) {
    try {
      out = await translateDirect(item, meta);
    } catch (err) {
      button.disabled = false;
      button.textContent = "ترجمه";
      throw err;
    }
  }
  item.tr = out.fa;
  AI.translations[itemKey(item)] = { fa: out.fa };
  writeTranslationCache(itemKey(item), out.fa);
  if (!post.isConnected) return;
  const block = el("div", "trad");
  block.innerHTML = `<span class="tl">ترجمه · FA</span><p>${esc(out.fa)}</p>`;
  post.querySelector(".post-text").after(block);
  button.remove();
}

/* One model call at a time: the free provider rate-limits, and the first
   failure (429/402) stops the batch instead of burning every queued post. */
let trQueue = Promise.resolve();
function queueTranslations(jobs) {
  trQueue = trQueue
    .then(async () => {
      for (const job of jobs) {
        try {
          await job();
        } catch {
          break;
        }
      }
    })
    .catch(() => {});
}

/* ---------------- studio ---------------- */

function openStudioFor(topicKey, angleIndex = 0) {
  const t = D.digest.topics.find((x) => x.key === topicKey);
  if (!t) return;
  const a = anglesFor(topicKey)[angleIndex];
  const ev = t.evidence && t.evidence[0];
  const label = faTitle(t);
  state.src = {
    key: topicKey,
    angleIndex,
    label,
    hook: a ? a.hook : label,
    angle: a ? a.angle : t.label,
    why: a ? a.why_now : "",
    platform: a ? a.platform : (t.platforms || [])[0] || "x",
    topicKey,
    quote: ev ? ev.title : t.label,
    author: ev ? ev.author : "",
    url: ev ? ev.url : "",
  };
  if (a) state.platform = a.platform;
  go("studio");
}

function currentSource() {
  if (state.src) return state.src;
  const t = D.digest.topics[0];
  const a = anglesFor(t.key)[0];
  const label = faTitle(t);
  state.src = {
    key: t.key,
    angleIndex: 0,
    label,
    hook: a ? a.hook : label,
    angle: a ? a.angle : t.label,
    why: a ? a.why_now : "",
    platform: a ? a.platform : (t.platforms || [])[0] || "x",
    topicKey: t.key,
    quote: t.evidence?.[0]?.title || t.label,
    author: t.evidence?.[0]?.author || "",
    url: t.evidence?.[0]?.url || "",
  };
  state.platform = state.src.platform;
  return state.src;
}

function renderStudio(view) {
  const src = currentSource();
  const list = anglesFor(src.topicKey);
  const idx = Math.min(src.angleIndex || 0, Math.max(0, list.length - 1));
  const angle = list[idx];

  view.innerHTML = `
    ${masthead("STUDIO · COMPOSE", `از زاویه تا <em>پست</em>`, "منبع و زاویه را انتخاب کن؛ متن با ساختار بومی هر پلتفرم ساخته می‌شود.")}

    <div class="panel">
      <label>SOURCE · منبع</label>
      <div class="sourcecard">
        <div class="quote">
          <b>${esc(src.hook)}</b>
          <span>${esc(src.label)}${src.author ? " · " + esc(src.author) : ""}</span>
        </div>
        <button class="btn ghost sm" id="pick-src">تغییر</button>
      </div>
    </div>

    ${
      list.length
        ? `<div class="panel">
            <label>ANGLE · زاویه</label>
            <div class="seg" id="angles">
              ${list.map((a, k) => `<button data-angle="${k}" class="${k === idx ? "on" : ""}">${STANCE[a.stance] || "زاویه"}</button>`).join("")}
            </div>
          </div>`
        : ""
    }

    <div class="panel">
      <label>PLATFORM · مقصد</label>
      <div class="seg" id="platform">
        ${[["x", "X"], ["linkedin", "LinkedIn"], ["telegram", "Telegram"], ["instagram", "Instagram"]]
          .map(([k, l]) => `<button data-plat="${k}" class="${state.platform === k ? "on" : ""}">${l}</button>`)
          .join("")}
      </div>
    </div>

    <div class="panel">
      <label>TONE · لحن</label>
      <div class="seg" id="tone">
        ${[["analytic", "تحلیلی"], ["story", "روایی"], ["check", "چک‌لیست"], ["ask", "پرسشی"]]
          .map(([k, l]) => `<button data-tone="${k}" class="${state.tone === k ? "on" : ""}">${l}</button>`)
          .join("")}
      </div>
      <label style="margin-top:14px">LENGTH · طول</label>
      <div class="seg" id="len">
        ${[["short", "کوتاه"], ["mid", "متوسط"], ["long", "بلند"]]
          .map(([k, l]) => `<button data-len="${k}" class="${state.length === k ? "on" : ""}">${l}</button>`)
          .join("")}
      </div>
    </div>

    <div class="outpanel">
      <div class="outhead"><b>خروجی</b><span class="tag" id="out-src"></span><span>${esc(SOURCES[state.platform]?.fa || "")}</span><span class="cnt" id="cnt"></span></div>
      <pre id="out" dir="rtl"></pre>
      <div class="outfoot">
        <button class="btn ghost" id="again">تولید دوباره</button>
        <button class="btn accent" id="copy">کپی</button>
      </div>
    </div>
    <p class="note">متن با مدل زبانی و از همین زاویه ساخته می‌شود (۲۰ تا ۶۰ ثانیه). تا آن موقع پیش‌نویس ساختاری می‌بینی. هر ترکیب یک بار ساخته و کش می‌شود.</p>`;

  $("#pick-src", view).addEventListener("click", openSourceSheet);
  $$("[data-angle]", view).forEach((b) =>
    b.addEventListener("click", () => {
      state.src.angleIndex = Number(b.dataset.angle);
      const a = list[Number(b.dataset.angle)];
      state.src.hook = a.hook;
      state.src.angle = a.angle;
      state.src.why = a.why_now;
      state.platform = a.platform;
      render();
    })
  );
  $$("[data-plat]", view).forEach((b) =>
    b.addEventListener("click", () => {
      state.platform = b.dataset.plat;
      render();
    })
  );
  $$("[data-tone]", view).forEach((b) =>
    b.addEventListener("click", () => {
      state.tone = b.dataset.tone;
      render();
    })
  );
  $$("[data-len]", view).forEach((b) =>
    b.addEventListener("click", () => {
      state.length = b.dataset.len;
      render();
    })
  );
  $("#again", view).addEventListener("click", () => {
    state.seed++;
    runCompose(view);
  });
  $("#copy", view).addEventListener("click", async () => {
    const text = $("#out", view).textContent;
    try {
      await navigator.clipboard.writeText(text);
      toast("کپی شد");
    } catch {
      toast("کپی نشد");
    }
  });
  runCompose(view);
}

/* claim the answer so a slow older request cannot overwrite a newer one */
let composeToken = 0;
const composeCache = new Map();

function composeKey() {
  return [
    state.src.topicKey || state.src.url || state.src.hook || "",
    state.src.angleIndex || 0,
    state.platform,
    state.tone,
    state.length,
    state.seed,
  ].join("|");
}

function paintCount(view, text) {
  const chars = [...text].length;
  const lim =
    state.platform === "x"
      ? state.length === "short"
        ? 280
        : 4000
      : state.platform === "linkedin"
        ? 3000
        : state.platform === "instagram"
          ? 2200
          : 4096;
  const c = $("#cnt", view);
  c.textContent =
    state.platform === "x" && state.length !== "short"
      ? `${fa(chars)} نویسه · ${fa(Math.max(1, Math.ceil(chars / 250)))} توییت`
      : `${fa(chars)} / ${fa(lim)}`;
  c.classList.toggle("over", chars > lim);
}

function paintResult(view, result) {
  const out = $("#out", view);
  if (!out) return;
  out.textContent = result.text || "";
  out.classList.remove("writing");
  const badge = $("#out-src", view);
  if (badge) {
    const llm = result.source === "llm";
    badge.textContent = result.pending ? "MODEL…" : llm ? "MODEL" : "DRAFT";
    badge.className = `tag ${llm || result.pending ? "llm" : ""}`;
  }
  paintCount(view, result.text || "");
}

/* ---------------- compose: server first, then the browser ---------------- */

const PLATFORM_LABEL = { x: "X (توییتر)", linkedin: "LinkedIn", instagram: "Instagram", telegram: "Telegram" };
const TONE_LABEL = {
  analytic: "تحلیلی و مستند",
  story: "روایی و شخصی",
  check: "عملی و چک‌لیستی",
  ask: "پرسشی و گفت‌وگوطلب",
};
const LENGTH_LABEL = { short: "کوتاه", mid: "متوسط", long: "بلند" };
const PLATFORM_RULES = {
  x: "یک توییت مستقل یا رشته‌ی کوتاه. هر توییت حداکثر ۲۸۰ نویسه. توییت اول باید به‌تنهایی ارزش خواندن داشته باشد؛ بین توییت‌ها خط «——» بگذار.",
  linkedin: "خط اول قلاب، بعد یک خط خالی، بعد پاراگراف‌های دو-سه خطی. دو یا سه نکته‌ی عملی بدون بولت‌های تزئینی. هشتگ فقط اگر واقعاً به دیده‌شدن کمک می‌کند، حداکثر سه‌تا.",
  instagram: "کاروسل شماره‌دار: هر اسلاید با «۱ —» شروع شود، حداکثر ۶ اسلاید، اسلاید آخر دعوت به ذخیره یا پاسخ.",
  telegram: "پست کانالی با خطوط کوتاه. حداکثر یک ایموجی در ابتدای هر بخش، منبع را در انتها بیاور، بدون تیترهای مارک‌داون.",
};
const COMPOSE_SYSTEM =
  "تو بهترین کاپی‌رایتر فارسی‌زبان در حوزه‌ی فناوری و کسب‌وکار هستی. فقط JSON برمی‌گردانی، بدون مقدمه و بدون بلوک کد.";

const cleanText = (v) => String(v ?? "").replace(/\s+/g, " ").trim();

function limitsFor(platform, length) {
  const base = { x: 280, linkedin: 3000, instagram: 2200, telegram: 4096 }[platform] || 3000;
  return platform === "x" ? (length === "short" ? 280 : base) : base;
}

function composePrompt(body) {
  const platform = body.platform || "x";
  const limit = limitsFor(platform, body.length);
  const variation = body.seed
    ? "\nاین نسخه باید با نسخه‌ی قبلی متفاوت باشد: قلاب و ترتیب جمله‌ها را عوض کن."
    : "";
  return (
    `یک پست برای ${PLATFORM_LABEL[platform] || platform} بنویس.\n` +
    `لحن: ${TONE_LABEL[body.tone] || body.tone}. طول: ${LENGTH_LABEL[body.length] || body.length} (سقف ${limit} نویسه).\n` +
    `قاعده‌ی این پلتفرم: ${PLATFORM_RULES[platform] || PLATFORM_RULES.x}\n\n` +
    "منبع واقعی (تنها چیزی که مجاز به استناد به آن هستی):\n" +
    `- عنوان/متن: ${cleanText(body.quote).slice(0, 600)}\n` +
    `- نویسنده/کانال: ${cleanText(body.author)} | منبع: ${cleanText(body.source)} | لینک: ${cleanText(body.url)}\n\n` +
    `زاویه‌ی انتخاب‌شده: ${cleanText(body.hook)}\n` +
    `توضیح زاویه: ${cleanText(body.angle)}\n` +
    `چرا الان: ${cleanText(body.why)}\n\n` +
    "قواعد سخت:\n" +
    "1. جمله‌ی اول باید کشش بسازد یا وعده‌ی مشخصی بدهد؛ با «امروز می‌خواهم درباره…» یا «در دنیای امروز» شروع نکن.\n" +
    "2. هر جمله باید از آزمون «خب که چی؟» رد شود؛ جمله‌ی تشریفاتی و پرکننده ننویس.\n" +
    "3. هیچ عدد، تاریخ، نقل‌قول یا ادعای تازه‌ای که در منبع نیست نساز.\n" +
    "4. فارسی طبیعی و محاوره‌ی حرفه‌ای؛ نه اداری، نه کتابی، نه ترجمه‌ای.\n" +
    "5. اگر منبع انگلیسی است، ترجمه‌ی تحت‌اللفظی نکن؛ معنا را به فارسی روان برسان.\n" +
    "6. اسم برند و محصول را دقیق بنویس.\n" +
    `7. یک فراخوان پایان طبیعی، نه «نظر شما چیست؟» تکراری.${variation}\n\n` +
    'خروجی: {"text":"متن نهایی پست"}'
  );
}

/* The structural draft, the same shape the server's fallback returns. */
function localDraft(body) {
  const platform = body.platform || "x";
  const hook = cleanText(body.hook || body.quote);
  const angle = cleanText(body.angle);
  const why = cleanText(body.why);
  const url = cleanText(body.url);
  const credit = [cleanText(body.author), cleanText(body.source)].filter(Boolean).join(" · ");
  const sentences = angle.split(/(?<=[.!؟])\s+/).filter(Boolean);
  const first = sentences[0] || angle;
  const second = sentences[1] || "";
  const third = sentences[2] || "";
  const cta = "اگر برایت مفید بود، برای کسی بفرست که همین تصمیم را دارد.";
  if (platform === "x") {
    return [hook, why || first, second || third, cta + (url ? "\n" + url : "")]
      .filter(Boolean)
      .join("\n\n——\n\n");
  }
  if (platform === "linkedin") {
    const text = [first, second, third].filter(Boolean).join("\n\n");
    const tail = credit || url ? `\n\nمنبع: ${credit}${url ? "\n" + url : ""}` : "";
    return `${hook}\n\n${why}\n\n${text}\n\n${cta}${tail}`;
  }
  if (platform === "telegram") {
    const lines = [`📌 ${hook}`, why, angle];
    if (credit || url) lines.push("🔗 " + [credit, url].filter(Boolean).join(" · "));
    lines.push(cta);
    return lines.filter(Boolean).join("\n\n");
  }
  const slides = [`۱ — ${hook}`, `۲ — ${why}`, `۳ — ${first}`, `۴ — ${second || third}`, `۵ — ${cta}`];
  return slides.filter((s) => s && !s.endsWith("— ")).join("\n");
}

const COMPOSED_KEYS = ["text", "post", "output", "content"];

function parseComposed(raw, keys = COMPOSED_KEYS) {
  let text = String(raw || "").trim();
  if (text.startsWith("```")) {
    text = text.replace(/^```[a-zA-Z]*\s*/, "").replace(/\s*```$/, "");
  }
  const start = text.indexOf("{");
  const end = text.lastIndexOf("}");
  if (start >= 0 && end > start) {
    try {
      const obj = JSON.parse(text.slice(start, end + 1));
      for (const key of keys) {
        if (typeof obj[key] === "string" && obj[key].trim()) return obj[key].trim();
      }
    } catch {}
  }
  return text;
}

/* Static hosting has no server to keep the provider key, but this endpoint is
   public and keyless, and it allows any origin. It is also the flakiest part
   of the app: it rate-limits, and a busy anonymous queue can answer 402/429.
   So: one bounded attempt, two slow retries, then the structural draft. */
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function askModel(messages) {
  const conf = HEALTH.llm_config || {};
  if (!conf.base_url) throw new Error("no model endpoint");
  const url = `${String(conf.base_url).replace(/\/$/, "")}/chat/completions`;
  const payload = JSON.stringify({
    model: conf.model || "openai",
    messages,
    stream: false,
    // Tells the provider which app is calling: the anonymous queue is kinder
    // to requests that identify themselves.
    referrer: location.origin,
  });
  let last = new Error("model unavailable");
  for (let attempt = 0; attempt < 3; attempt++) {
    if (attempt) await sleep(attempt === 1 ? 4000 : 9000);
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 50000);
    try {
      const res = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: payload,
        signal: ctrl.signal,
      });
      if (!res.ok) {
        last = new Error(`HTTP ${res.status}`);
        if (![402, 429, 500, 502, 503, 504].includes(res.status)) throw last;
        continue;
      }
      const data = await res.json();
      return data?.choices?.[0]?.message?.content || "";
    } catch (err) {
      last = err instanceof Error ? err : new Error(String(err));
      if (!/aborted|AbortError|Failed to fetch|NetworkError/i.test(String(last.message))) {
        throw last;
      }
    } finally {
      clearTimeout(timer);
    }
  }
  throw last;
}

async function composeDirect(body) {
  const raw = await askModel([
    { role: "system", content: COMPOSE_SYSTEM },
    { role: "user", content: composePrompt(body) },
  ]);
  const text = parseComposed(raw);
  if (!text) throw new Error("empty answer");
  return { ok: true, text, source: "llm", note: "" };
}

/* Same contract as POST /api/translate, run in the browser for static hosting. */
async function translateDirect(item, meta) {
  const raw = await askModel([
    { role: "system", content: "تو مترجم حرفه‌ای فناوری از انگلیسی به فارسی هستی. فقط JSON برمی‌گردانی." },
    {
      role: "user",
      content:
        `این پست ${meta.en} را به فارسی روان برگردان. اسم برند، محصول و عدد را دست نزن.\n` +
        `لینک: ${cleanText(item.url)}\n\nمتن:\n${cleanText(item.text).slice(0, 1500)}\n\n` +
        'خروجی: {"fa":"ترجمه"}',
    },
  ]);
  const text = parseComposed(raw, ["fa", "translation", "text"]);
  if (!text) throw new Error("empty answer");
  return { ok: true, fa: text };
}

async function runCompose(view) {
  const out = $("#out", view);
  if (!out) return;
  const key = composeKey();
  const token = ++composeToken;
  const cached = composeCache.get(key);
  if (cached) {
    paintResult(view, cached);
    return;
  }
  const src = state.src;
  const body = {
    hook: src.hook,
    angle: src.angle,
    why: src.why,
    quote: src.quote,
    author: src.author,
    source: SOURCES[src.platform]?.fa || src.platform || "",
    url: src.url || "",
    platform: state.platform,
    tone: state.tone,
    length: state.length,
    seed: state.seed,
  };

  // Never an empty panel: the structural draft shows while the model writes.
  paintResult(view, { text: localDraft(body), source: "local", pending: true });

  // Static hosting answers /api/compose with 501; asking first only logs an
  // error and delays the real provider call on every single draft.
  if (!isStatic()) {
    try {
      const result = await api("/api/compose", {
        method: "POST",
        body: JSON.stringify(body),
      });
      if (token !== composeToken) return;
      if (result.source === "llm") composeCache.set(key, result);
      paintResult(view, result);
      if (result.source === "local") {
        toast(result.note ? "مدل جواب نداد؛ پیش‌نویس ساختاری" : "پیش‌نویس ساختاری");
      }
      return;
    } catch {
      // The server refused; the provider call below is the fallback.
    }
  }

  try {
    const direct = await composeDirect(body);
    if (token !== composeToken) return;
    composeCache.set(key, direct);
    paintResult(view, direct);
  } catch {
    if (token !== composeToken) return;
    paintResult(view, { text: localDraft(body), source: "local" });
    toast("مدل شلوغ بود · پیش‌نویس ساختاری؛ «تولید دوباره» را بزن");
  }
}

/* ---------------- source sheet ---------------- */

function openSourceSheet() {
  const body = $("#sheet-body");
  body.innerHTML = "";
  $("#sheet-sub").textContent = `${fa(D.digest.topics.length)} موضوع · ${fa(D.digest.picks.length)} انتخاب`;

  D.digest.picks.forEach((p, i) => {
    const a = anglesFor(p.topic_key)[0];
    const row = el("button", "sheet-row");
    row.style.setProperty("--hue", `var(--p-${p.platform})`);
    row.innerHTML = `<span class="m">${icon(SOURCES[p.platform]?.icon || "radar.svg")}</span>
      <span class="txt"><b>${esc(a ? a.hook : p.hook)}</b><small>انتخاب ${fa(i + 1)} · ${esc(SOURCES[p.platform]?.fa || p.platform)}</small></span>`;
    row.addEventListener("click", () => {
      openStudioFor(p.topic_key);
      $("#source-sheet").close();
    });
    body.appendChild(row);
  });

  D.digest.topics.forEach((t) => {
    const row = el("button", "sheet-row");
    const first = (t.platforms || [])[0] || "x";
    row.style.setProperty("--hue", `var(--p-${first})`);
    row.innerHTML = `<span class="m">${icon(SOURCES[first]?.icon || "radar.svg")}</span>
      <span class="txt"><b>${esc(prettyHook(t, faTitle(t)))}</b><small>موضوع · ${fa(t.post_count ?? 0)} پست</small></span>`;
    row.addEventListener("click", () => {
      openStudioFor(t.key);
      $("#source-sheet").close();
    });
    body.appendChild(row);
  });

  body.scrollTop = 0;
  $("#source-sheet").showModal();
}

/* ---------------- settings ---------------- */

function renderSettings(view) {
  // A source that answers 200 but whose newest post is days old is not healthy
  // to the reader: the sources tab already says "کهنه" for it, so this panel
  // must not round the same rows up to "۱۱ از ۱۱ سالم".
  const rows = Object.keys(SOURCES).map((k) => healthFor(k));
  const healthy = rows.filter((r) => r.status === "healthy" && r.fresh !== false).length;
  const stale = rows.filter((r) => r.status === "healthy" && r.fresh === false).length;
  const total = num(Object.values(D.counts).reduce((a, b) => a + b, 0));
  const engine = D.digest.engine || {};
  const samples = Number((engine.calibration || {}).samples || engine.feedback_samples || 0);
  const confidence = engine.confidence === "high" ? "بالا" : engine.confidence === "medium" ? "متوسط" : "کم";
  const fb = feedbackCounts();
  view.innerHTML = `
    ${masthead("SETTINGS · TANZIMAT", `تنظیمات`, "وضعیت منابع، بازخورد، نصب روی گوشی و تم.")}
    <div class="panel">
      <div class="kv"><span>منابع سالم</span><span>${fa(healthy)} از ${fa(Object.keys(SOURCES).length)}${stale ? ` · ${fa(stale)} کهنه` : ""}</span></div>
      <div class="kv"><span>پست ذخیره‌شده</span><span>${total}</span></div>
      <div class="kv"><span>آخرین اجرا</span><span>${fa(D.digest.day || "—")}</span></div>
      <div class="kv"><span>مدل متن</span><span>${HEALTH.llm ? "فعال" : "خاموش · ساختاری"}</span></div>
      <div class="kv" style="border:0"><span>نسخه</span><span>${esc(HEALTH.version || "—")}</span></div>
    </div>
    <div class="panel">
      <label>FEEDBACK · بازخورد</label>
      <p class="note">هر ضربه روی «کاربردی / ضعیف» و هر عددی که اینجا ثبت کنی، در همین مرورگر می‌ماند. «برون‌بری» یک فایل JSON می‌دهد؛ با <code>python -m trendpilot feedback --file فایل.json</code> واردش کن تا رتبه‌بندی فردا با عملکرد واقعی کالیبره شود.</p>
      <div class="kv"><span>امتیاز ایده‌ها</span><span>${fa(fb.ratings.length)}</span></div>
      <div class="kv"><span>عملکرد ثبت‌شده</span><span>${fa(fb.performance.length)}</span></div>
      <div class="kv" style="border:0"><span>کالیبراسیون فعلی</span><span>${fa(samples)} پست · اطمینان ${confidence}</span></div>
      <div class="fbbtns">
        <button class="btn accent" id="fb-export">برون‌بری بازخورد</button>
        <button class="btn" id="fb-perf">ثبت عملکرد پست</button>
      </div>
      <div id="fb-form" hidden>
        <div class="fbgrid">
          <label>پلتفرم<select id="fb-platform">${Object.entries(SOURCES)
            .map(([k, m]) => `<option value="${k}">${esc(m.fa)}</option>`)
            .join("")}</select></label>
          <label>ایمپرشن<input id="fb-impressions" type="number" min="0" inputmode="numeric" value="0" /></label>
          <label>لایک<input id="fb-likes" type="number" min="0" inputmode="numeric" value="0" /></label>
          <label>کامنت<input id="fb-comments" type="number" min="0" inputmode="numeric" value="0" /></label>
          <label>شیر<input id="fb-shares" type="number" min="0" inputmode="numeric" value="0" /></label>
        </div>
        <button class="btn accent" id="fb-save">ذخیره در صف</button>
      </div>
    </div>
    <div class="panel">
      <label>THEME · تم</label>
      <div class="seg" id="theme-seg">
        <button data-theme="day" class="${document.documentElement.dataset.theme === "day" ? "on" : ""}">روشن</button>
        <button data-theme="night" class="${document.documentElement.dataset.theme === "night" ? "on" : ""}">شب</button>
      </div>
    </div>
    <p class="note">نصب: اندروید → منوی مرورگر → افزودن به صفحه‌ی خانه. آیفون → اشتراک‌گذاری → Add to Home Screen. برای نصب باید روی HTTPS یا localhost باشی.</p>`;

  $$("[data-theme]", view).forEach((b) =>
    b.addEventListener("click", () => {
      setTheme(b.dataset.theme);
      render();
    })
  );
  $("#fb-export").addEventListener("click", exportFeedback);
  $("#fb-perf").addEventListener("click", () => {
    const form = $("#fb-form");
    form.hidden = !form.hidden;
    if (!form.hidden) form.scrollIntoView({ block: "nearest", behavior: "smooth" });
  });
  $("#fb-save").addEventListener("click", () => {
    const value = (id) => Math.max(0, Number($(id).value) || 0);
    addPerformance(
      $("#fb-platform").value,
      value("#fb-impressions"),
      value("#fb-likes"),
      value("#fb-comments"),
      value("#fb-shares")
    );
    render();
  });
}

/* ---------------- chrome ---------------- */

function setTheme(mode) {
  document.documentElement.dataset.theme = mode;
  try {
    localStorage.setItem("radar-theme", mode);
  } catch {}
  const meta = $("meta[name=theme-color]");
  if (meta) meta.setAttribute("content", mode === "night" ? "#080d0c" : "#eef2f1");
}

/* A scheduler that silently misses a day used to leave yesterday's digest on
   screen with today's date. Say it out loud instead: the newest digest date is
   the only honest freshness signal the static app has. */
function digestAgeDays() {
  const iso = D && D.digest && D.digest.date;
  if (!iso) return 0;
  const parts = String(iso).split("-").map(Number);
  if (parts.length !== 3 || parts.some((n) => !Number.isFinite(n))) return 0;
  // Compare calendar dates: the digest is published for the reader's day, and
  // a UTC comparison kept yesterday's page looking fresh until 03:30 in Tehran.
  const then = Date.UTC(parts[0], parts[1] - 1, parts[2]);
  const today = new Date();
  const now = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate());
  return Math.max(0, Math.floor((now - then) / 86400000));
}

function guardFreshness() {
  const days = digestAgeDays();
  document.documentElement.classList.toggle("digest-stale", days >= 1);
  let bar = $("#stale");
  if (days < 1) {
    if (bar) bar.remove();
    return;
  }
  if (!bar) {
    bar = el("div", "stale");
    bar.id = "stale";
    bar.setAttribute("role", "status");
    $("#top").after(bar);
  }
  bar.innerHTML = `<b>دیجست امروز منتشر نشده</b><span>آخرین نسخه ${fa(days)} روز قدمت دارد؛ زمان‌بند را بررسی کن.</span>`;
}

let toastTimer = 0;
function toast(msg) {
  const n = $("#toast");
  n.textContent = msg;
  n.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => n.classList.remove("show"), 1800);
}

function boot() {
  try {
    const saved = localStorage.getItem("radar-theme");
    if (saved) document.documentElement.dataset.theme = saved;
  } catch {}
  if (!REDUCED_MOTION) document.documentElement.classList.add("js-anim");
  $("#stamp-date").textContent = fa((D.digest.day || "").replace(/[۰-۹]/g, (d) => String(FA.indexOf(d)))) || "امروز";
  guardFreshness();

  buildDock();
  $("#theme").addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "night" ? "day" : "night";
    setTheme(next);
    render();
  });
  $("#source-sheet [data-close]").addEventListener("click", () => $("#source-sheet").close());
  $("#source-sheet").addEventListener("click", (e) => {
    if (e.target === $("#source-sheet")) $("#source-sheet").close();
  });
  window.addEventListener("hashchange", render);
  window.addEventListener("resize", movePill);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(movePill);
  if (window.ResizeObserver && $("#dock")) new ResizeObserver(movePill).observe($("#dock"));
  window.addEventListener(
    "scroll",
    () => $("#top").classList.toggle("scrolled", window.scrollY > 6),
    { passive: true }
  );
  const progress = el("i", "scroll-progress");
  document.body.appendChild(progress);
  const paintProgress = () => {
    const root = document.documentElement;
    const max = root.scrollHeight - root.clientHeight;
    progress.style.transform = `scaleX(${max > 0 ? Math.min(1, root.scrollTop / max) : 0})`;
  };
  window.addEventListener("scroll", paintProgress, { passive: true });
  paintProgress();
  window.addEventListener("online", () => setOnline(true));
  window.addEventListener("offline", () => setOnline(false));
  render();
  requestAnimationFrame(() => {
    // nudge the compositor so the dock's active tab paints on the very first frame
    window.scrollTo(0, 1);
    window.scrollTo(0, 0);
  });
  if ("serviceWorker" in navigator && location.protocol !== "file:") {
    navigator.serviceWorker.register("./sw.js").catch(() => {});
  }
}

async function start() {
  const shell = $("#view");
  shell.innerHTML = `<div class="masthead"><div class="kicker"><b>LOADING</b></div><h1 class="display">رادار</h1><p class="deck">در حال خواندن آخرین اجرا…</p></div><div class="skel"></div><div class="skel"></div>`;
  try {
    const [digest, feeds, content, health] = await Promise.all([
      api("/api/digest"),
      api("/api/feeds"),
      api("/api/content").catch(() => ({ topics: [], translations: {} })),
      api("/api/health").catch(() => ({})),
    ]);
    AI = {
      topics: content.topics || [],
      translations: { ...readTranslationCache(), ...(content.translations || {}) },
    };
    buildModel(digest, feeds.counts || {}, health);
    cacheWrite(digest);
    setOnline(true);
    boot();
  } catch (err) {
    const cached = cacheRead();
    if (cached) {
      buildModel(cached, {}, {});
      AI = AI || { topics: [], translations: {} };
      setOnline(false);
      boot();
      toast("آفلاین · آخرین نسخهٔ ذخیره‌شده");
      return;
    }
    shell.innerHTML = `${masthead("OFFLINE", "داده‌ای نیست", "سرور جواب نداد و نسخهٔ ذخیره‌شده هم پیدا نشد.")}<p class="note">${esc(err.message)}</p><button class="btn accent" id="retry">تلاش دوباره</button>`;
    const retry = $("#retry");
    if (retry) retry.addEventListener("click", () => location.reload());
  }
}

start();
