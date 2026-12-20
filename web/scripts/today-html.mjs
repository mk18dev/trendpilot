/**
 * Render the static /today page from a digest snapshot.
 *
 * Kept as a pure function so the heading bug that shipped on 2026-12-19 is
 * tested without running a build: 23 of 40 cards had no `title`, because the
 * expansion step wrote `title: ""` for model cards, and the page rendered
 * `<h3></h3>` for every one of them.
 */
const esc = (value) =>
  String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");

const norm = (value) =>
  String(value ?? "")
    .replace(/\s+/g, " ")
    .trim();

/** Heading and optional supporting line for one card. Never returns empty heading if a hook exists. */
export function cardHeading(idea, topic) {
  const topicName = norm(topic?.fa || topic?.label);
  const title = norm(idea?.title);
  const hook = norm(idea?.hook);
  if (title && title !== topicName) {
    return { heading: title, hook: hook && hook !== title ? hook : "" };
  }
  return { heading: hook || title || topicName, hook: "" };
}

export function renderToday(digest) {
  const topics = digest.topics ?? [];
  const ideas = digest.ideas ?? [];
  if (!topics.length) return null;

  const perTopic = new Map();
  for (const idea of ideas) {
    const list = perTopic.get(idea.topic_key) ?? [];
    list.push(idea);
    perTopic.set(idea.topic_key, list);
  }

  const date = digest.date_label ?? digest.date ?? "";
  const stats = digest.stats?.citations ?? {};
  const sections = topics
    .map((topic) => {
      // Every card, not the first four: the page describes itself as "N ideas"
      // and a crawler that only sees 19 of 32 would be told the wrong number.
      const cards = perTopic.get(topic.key) ?? [];
      const items = cards
        .map((idea) => {
          const { heading, hook } = cardHeading(idea, topic);
          const quote = idea.source_quote
            ? `<blockquote>${esc(idea.source_quote)}</blockquote>`
            : "";
          const source = idea.source_url
            ? `<a class="src" href="${esc(idea.source_url)}" rel="noopener">${esc(
                idea.source_platform ?? "منبع"
              )}</a>`
            : "";
          return `<li><h3>${esc(heading)}</h3>
          ${hook ? `<p class="hook">${esc(hook)}</p>` : ""}
          ${quote}
          ${source}</li>`;
        })
        .join("\n");
      return `<section>
        <h2>${esc(topic.fa || topic.label)}</h2>
        <p class="meta">${esc(
          (topic.platforms ?? []).join(" · ") || "یک منبع"
        )} · ${Number(topic.post_count ?? 0)} پست</p>
        <ol>${items}</ol>
      </section>`;
    })
    .join("\n");

  const jsonLd = {
    "@context": "https://schema.org",
    "@type": "ItemList",
    name: `موضوع‌های امروز رادار ترند — ${date}`,
    numberOfItems: topics.length,
    itemListElement: topics.map((topic, index) => ({
      "@type": "ListItem",
      position: index + 1,
      name: topic.fa || topic.label,
    })),
  };

  return `<!doctype html>
<html lang="fa" dir="rtl">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>موضوع‌های امروز | رادار ترند</title>
    <meta name="description" content="موضوع‌های داغ ${esc(date)} از ${topics.length} موضوع و ${
      ideas.length
    } ایده، هر کارت با جملهٔ نقل‌شده و لینک پست اصلی." />
    <link rel="canonical" href="https://trendpilot-eight.vercel.app/today" />
    <meta property="og:type" content="website" />
    <meta property="og:title" content="موضوع‌های امروز | رادار ترند" />
    <meta property="og:locale" content="fa_IR" />
    <link rel="icon" type="image/png" sizes="192x192" href="/icons/icon-192.png" />
    <script type="application/ld+json">${JSON.stringify(jsonLd)}</script>
    <style>
      :root { --bg: #f6f4ef; --card: #fffdf8; --ink: #1b1a17; --muted: #5d5a52; --faint: #57534a; --line: #ded9cd; --accent: #a83c26; }
      * { box-sizing: border-box; }
      body { margin: 0; background: var(--bg); color: var(--ink); font-family: Vazirmatn, "Segoe UI", Tahoma, sans-serif; line-height: 1.9; font-size: 15px; }
      main { max-width: 860px; margin: 0 auto; padding: 28px 18px 72px; }
      header { border-bottom: 2px solid var(--ink); padding-bottom: 12px; margin-bottom: 20px; }
      h1 { font-size: 25px; margin: 4px 0 6px; }
      h2 { font-size: 18px; margin: 0 0 2px; }
      h3 { font-size: 15px; margin: 0; }
      .meta { font-size: 12px; color: var(--faint); margin: 0 0 10px; }
      .kicker, .counts { font-size: 12px; color: var(--faint); }
      section { background: var(--card); border: 1px solid var(--line); border-radius: 14px; padding: 14px 16px; margin: 0 0 14px; }
      ol { margin: 0; padding-inline-start: 18px; }
      li { margin: 12px 0; font-size: 14px; }
      .hook { margin: 2px 0 4px; color: var(--muted); }
      blockquote { margin: 4px 0; padding-inline-start: 10px; border-inline-start: 2px solid var(--line); font-size: 13px; color: var(--muted); direction: ltr; text-align: start; }
      .src { font-size: 12px; color: var(--accent); }
      footer { margin-top: 28px; padding-top: 10px; border-top: 1px solid var(--line); font-size: 12px; color: var(--faint); }
      footer a { color: var(--accent); }
    </style>
  </head>
  <body>
    <main>
      <header>
        <p class="kicker">رادار ترند · TrendPilot</p>
        <h1>موضوع‌های امروز — ${esc(date)}</h1>
        <p class="counts">${topics.length} موضوع · ${ideas.length} ایده · ${
          stats.with_quote ?? 0
        } کارت با جملهٔ نقل‌شده از پست اصلی</p>
      </header>
      ${sections}
      <footer>
        این صفحه از همان اسنپ‌شات <code>digest.json</code> ساخته می‌شود که
        <a href="/">برنامهٔ رادار</a> می‌خواند. <a href="/report">کارنامهٔ ممیزی</a> ·
        <a href="/privacy">حریم خصوصی</a> · <a href="/terms">شرایط</a> · <a href="/contact">تماس</a>
      </footer>
    </main>
  </body>
</html>
`;
}
