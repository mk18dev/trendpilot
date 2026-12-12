import { useEffect, useMemo, useState } from "react";
import { evidenceDepth, evidenceLinks, faTitle, topicByKey, CONFIDENCE_FA } from "../lib/data";
import { fa, publishedLabel } from "../lib/format";
import { ratingOf, saveRating } from "../lib/api";
import {
  FAMILY,
  GOAL,
  effortOf,
  familyOf,
  goalOf,
  playbookFor,
  PLATFORM_STEPS,
  type Family,
  type Goal,
} from "../lib/playbook";
import { CATEGORY, categoryMeta, categoryOf } from "../lib/taxonomy";
import { FORMAT, SOURCES } from "../lib/sources";
import { Icon, vars } from "../lib/ui";
import { useApp } from "../state/store";
import type { Digest, Idea, RatingRow, Topic } from "../lib/types";
import { Masthead } from "./parts";

interface Row {
  topic: Topic;
  idea: Idea;
  label: string;
  category: string;
  family: Family;
  goal: Goal;
  effort: number;
}

type GroupBy = "platform" | "category" | "goal";
type SortBy = "score" | "effort" | "topic";

function tally(rows: Row[], pick: (row: Row) => string): Map<string, number> {
  const map = new Map<string, number>();
  for (const row of rows) {
    const key = pick(row);
    map.set(key, (map.get(key) ?? 0) + 1);
  }
  return map;
}

const PLATFORM_ORDER = Object.keys(SOURCES);

/** Cards mounted per group before the "more" button. */
const CHUNK = 12;

export function Ideas() {
  const { digest, content, openStudioFor, toast } = useApp();
  const [platform, setPlatform] = useState<string | null>(null);
  const [family, setFamily] = useState<Family | null>(null);
  const [goal, setGoal] = useState<Goal | null>(null);
  const [format, setFormat] = useState<string | null>(null);
  const [category, setCategory] = useState<string | null>(null);
  const [group, setGroup] = useState<GroupBy>("platform");
  const [sort, setSort] = useState<SortBy>("score");
  const [query, setQuery] = useState("");
  const [shown, setShown] = useState(CHUNK);
  const [, setVersion] = useState(0);

  const rows = useMemo<Row[]>(() => {
    const out: Row[] = [];
    for (const idea of digest.ideas ?? []) {
      const topic = topicByKey(digest, idea.topic_key);
      if (!topic || !idea.hook) continue;
      out.push({
        topic,
        idea,
        label: idea.topic_fa ?? faTitle(content, topic),
        category: categoryOf(topic),
        family: familyOf(idea.format),
        goal: goalOf(idea.format),
        effort: effortOf(idea.format),
      });
    }
    out.sort(
      (a, b) =>
        (b.idea.score ?? 0) - (a.idea.score ?? 0) ||
        PLATFORM_ORDER.indexOf(a.idea.platform ?? "") - PLATFORM_ORDER.indexOf(b.idea.platform ?? "")
    );
    return out;
  }, [digest, content]);

  const match = (row: Row, skip?: string) => {
    if (skip !== "platform" && platform && row.idea.platform !== platform) return false;
    if (skip !== "family" && family && row.family !== family) return false;
    if (skip !== "goal" && goal && row.goal !== goal) return false;
    if (skip !== "format" && format && row.idea.format !== format) return false;
    if (skip !== "category" && category && row.category !== category) return false;
    if (query.trim()) {
      const need = query.trim().toLowerCase();
      const hay = `${row.idea.hook} ${row.idea.angle} ${row.idea.why} ${row.label}`.toLowerCase();
      if (!hay.includes(need)) return false;
    }
    return true;
  };

  const countOf = (pick: (row: Row) => boolean, skip: string) =>
    rows.reduce((sum, row) => (match(row, skip) && pick(row) ? sum + 1 : sum), 0);

  const filtered = rows.filter((row) => match(row));

  // All 109 cards used to mount at once: 6,469 DOM nodes on a phone, where the
  // first 48 cost 2,978. Twelve per group paints the view quicker and the rest
  // is one tap away; the group heading still counts every idea.
  const filterKey = [platform, family, goal, format, category, query, group, sort].join("|");
  useEffect(() => {
    setShown(CHUNK);
  }, [filterKey]);

  const platformCounts = useMemo(() => tally(rows, (row) => row.idea.platform ?? ""), [rows]);
  const formatCounts = useMemo(() => tally(rows, (row) => row.idea.format ?? ""), [rows]);
  const categoryCounts = useMemo(() => tally(rows, (row) => row.category), [rows]);

  const mixed = Boolean(platform || family || goal || format || category || query.trim());

  const reset = () => {
    setPlatform(null);
    setFamily(null);
    setGoal(null);
    setFormat(null);
    setCategory(null);
    setQuery("");
  };

  const groups = useMemo(() => {
    const buckets = new Map<string, Row[]>();
    for (const row of filtered) {
      const key =
        group === "platform" ? row.idea.platform ?? "" : group === "goal" ? row.goal : row.category;
      const list = buckets.get(key) ?? [];
      list.push(row);
      buckets.set(key, list);
    }
    const weight = (key: string) => {
      if (group === "platform") return PLATFORM_ORDER.indexOf(key);
      if (group === "goal") return Object.keys(GOAL).indexOf(key);
      return Object.keys(CATEGORY).indexOf(key);
    };
    let entries: [string, Row[]][] = [...buckets.entries()];
    entries.sort((a, b) => weight(a[0]) - weight(b[0]) || b[1].length - a[1].length);
    if (sort === "effort") {
      entries = entries.map(([key, list]) => [
        key,
        [...list].sort((a, b) => a.effort - b.effort),
      ]);
    } else if (sort === "topic") {
      entries = entries.map(([key, list]) => [
        key,
        [...list].sort((a, b) => a.label.localeCompare(b.label, "fa")),
      ]);
    }
    return entries;
  }, [filtered, group, sort]);

  const rate = (idea: Idea, topicKey: string, verdict: number) => {
    const row: RatingRow = {
      idea_id: idea.id ?? null,
      topic_key: topicKey,
      platform: idea.platform ?? "",
      format: idea.format ?? "",
      verdict,
      created_at: Math.floor(Date.now() / 1000),
    };
    const current = ratingOf<RatingRow>(idea);
    const removing = current?.verdict === verdict;
    saveRating(row, !removing);
    toast(removing ? "بازخورد برداشته شد" : verdict > 0 ? "ثبت شد · کاربردی" : "ثبت شد · ضعیف");
    setVersion((value) => value + 1);
  };

  const groupMeta = (key: string) => {
    if (group === "platform") {
      const meta = SOURCES[key];
      return {
        fa: meta?.fa ?? key,
        en: meta?.en ?? "",
        icon: meta?.icon ?? "radar.svg",
        hue: meta?.hue ?? "--accent",
        hint: "",
      };
    }
    if (group === "goal") {
      const meta = GOAL[key as Goal] ?? GOAL.authority;
      return { fa: meta.fa, en: meta.en, icon: "sliders.svg", hue: "--accent", hint: meta.hint };
    }
    const meta = categoryMeta(key);
    return { fa: meta.fa, en: meta.en, icon: meta.icon, hue: meta.hue, hint: "" };
  };

  return (
    <>
      <Masthead
        kicker="ANGLES · ZAVIYE"
        title={
          <>
            <em>{fa(rows.length)}</em> ایده، {fa(groups.length)} گروه
          </>
        }
        deck="با چهار فیلتر مستقل بگرد: کجا منتشر می‌کنی، چه هدفی داری، از چه جنسی و در چه قالبی. هر کارت می‌گوید همان ایده را قدم‌به‌قدم چطور بنویسی."
      />

      <div className="searchrow">
        <label className="searchbox">
          <Icon name="radar.svg" />
          <input
            type="search"
            value={query}
            placeholder="جست‌وجو در ایده‌ها و موضوع‌ها…"
            aria-label="جست‌وجو در ایده‌ها"
            onChange={(event) => setQuery(event.target.value)}
          />
          {query ? (
            <button type="button" aria-label="پاک کردن جست‌وجو" onClick={() => setQuery("")}>
              <Icon name="close.svg" />
            </button>
          ) : null}
        </label>
        <div className="sortseg" role="group" aria-label="مرتب‌سازی">
          <span>مرتب:</span>
          {(
            [
              ["score", "کشش"],
              ["effort", "کم‌زحمت"],
              ["topic", "موضوع"],
            ] as [SortBy, string][]
          ).map(([value, label]) => (
            <button
              key={value}
              type="button"
              className={sort === value ? "on" : undefined}
              aria-pressed={sort === value}
              onClick={() => setSort(value)}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className="toolbar">
        <div className="facet" role="group" aria-label="هدف پست">
          <div className="facet-head">
            <b>هدف پست چیست؟</b>
            <span>نتیجه‌ای که می‌خواهی</span>
          </div>
          <div className="opts">
            <button
              type="button"
              className={goal === null ? "on" : undefined}
              aria-pressed={goal === null}
              onClick={() => setGoal(null)}
            >
              همه <span className="cnt">{fa(rows.length)}</span>
            </button>
            {(Object.keys(GOAL) as Goal[]).map((key) => (
              <button
                key={key}
                type="button"
                className={goal === key ? "on" : undefined}
                aria-pressed={goal === key}
                title={GOAL[key].hint}
                onClick={() => setGoal(goal === key ? null : key)}
              >
                {GOAL[key].fa}
                <span className="cnt">{fa(countOf((row) => row.goal === key, "goal"))}</span>
              </button>
            ))}
          </div>
        </div>

        <div className="facet" role="group" aria-label="دسته موضوع">
          <div className="facet-head">
            <b>موضوعش چیست؟</b>
            <span>دستهٔ محتوایی</span>
          </div>
          <div className="opts">
            <button
              type="button"
              className={category === null ? "on" : undefined}
              aria-pressed={category === null}
              onClick={() => setCategory(null)}
            >
              همه <span className="cnt">{fa(rows.length)}</span>
            </button>
            {[...categoryCounts.entries()]
              .sort((a, b) => b[1] - a[1])
              .map(([key]) => {
                const meta = categoryMeta(key);
                return (
                  <button
                    key={key}
                    type="button"
                    className={category === key ? "on" : undefined}
                    aria-pressed={category === key}
                    onClick={() => setCategory(category === key ? null : key)}
                  >
                    <Icon name={meta.icon} />
                    {meta.fa}
                    <span className="cnt">{fa(countOf((row) => row.category === key, "category"))}</span>
                  </button>
                );
              })}
          </div>
        </div>

        <div className="facet" role="group" aria-label="پلتفرم هدف">
          <div className="facet-head">
            <b>کجا منتشر کنم؟</b>
            <span>پلتفرم هدف</span>
          </div>
          <div className="opts">
            <button
              type="button"
              className={platform === null ? "on" : undefined}
              aria-pressed={platform === null}
              onClick={() => setPlatform(null)}
            >
              همه <span className="cnt">{fa(rows.length)}</span>
            </button>
            {[...platformCounts.entries()].map(([key]) => (
              <button
                key={key}
                type="button"
                className={platform === key ? "on" : undefined}
                aria-pressed={platform === key}
                onClick={() => setPlatform(platform === key ? null : key)}
              >
                {SOURCES[key] ? <Icon name={SOURCES[key].icon} /> : null}
                {SOURCES[key]?.fa ?? key}{" "}
                <span className="cnt">{fa(countOf((row) => row.idea.platform === key, "platform"))}</span>
              </button>
            ))}
          </div>
        </div>

        <div className="facet" role="group" aria-label="جنس زاویه">
          <div className="facet-head">
            <b>چه جنسی داشته باشد؟</b>
            <span>نوع استدلال</span>
          </div>
          <div className="opts">
            <button
              type="button"
              className={family === null ? "on" : undefined}
              aria-pressed={family === null}
              onClick={() => setFamily(null)}
            >
              هر چهار
            </button>
            {(Object.keys(FAMILY) as Family[]).map((key) => (
              <button
                key={key}
                type="button"
                className={family === key ? "on" : undefined}
                aria-pressed={family === key}
                title={FAMILY[key].hint}
                onClick={() => setFamily(family === key ? null : key)}
              >
                {FAMILY[key].fa}{" "}
                <span className="cnt">{fa(countOf((row) => row.family === key, "family"))}</span>
              </button>
            ))}
          </div>
        </div>

        <div className="facet" role="group" aria-label="قالب اجرا">
          <div className="facet-head">
            <b>در چه قالبی؟</b>
            <span>شکل پست</span>
          </div>
          <div className="opts">
            <button
              type="button"
              className={format === null ? "on" : undefined}
              aria-pressed={format === null}
              onClick={() => setFormat(null)}
            >
              همه
            </button>
            {[...formatCounts.entries()]
              .sort((a, b) => b[1] - a[1])
              .map(([key]) => (
                <button
                  key={key}
                  type="button"
                  className={format === key ? "on" : undefined}
                  aria-pressed={format === key}
                  onClick={() => setFormat(format === key ? null : key)}
                >
                  {FORMAT[key] ?? key}{" "}
                  <span className="cnt">{fa(countOf((row) => row.idea.format === key, "format"))}</span>
                </button>
              ))}
          </div>
        </div>
      </div>

      <div className="resultline">
        <span>
          <b>{fa(filtered.length)}</b> ایده از <b>{fa(rows.length)}</b> · {fa(groups.length)} گروه
        </span>
        <span className="grouptabs" role="group" aria-label="گروه‌بندی">
          <span>گروه:</span>
          {(
            [
              ["platform", "پلتفرم"],
              ["category", "موضوع"],
              ["goal", "هدف"],
            ] as [GroupBy, string][]
          ).map(([value, label]) => (
            <button
              key={value}
              type="button"
              className={group === value ? "on" : undefined}
              aria-pressed={group === value}
              onClick={() => setGroup(value)}
            >
              {label}
            </button>
          ))}
        </span>
        {mixed ? (
          <button type="button" onClick={reset}>
            پاک کردن فیلترها
          </button>
        ) : null}
      </div>

      {filtered.length === 0 ? (
        <div className="empty">
          <b>این ترکیب هیچ ایده‌ای ندارد</b>
          جست‌وجو یا فیلترها را کمتر کن؛ با «پاک کردن فیلترها» همهٔ ایده‌ها برمی‌گردند.
          <div>
            <button type="button" className="btn accent" onClick={reset}>
              برگرد به همه
            </button>
          </div>
        </div>
      ) : null}

      {groups.map(([key, list]) => {
        const meta = groupMeta(key);
        const visible = list.slice(0, shown);
        return (
          <section key={key} aria-label={`ایده‌های ${meta.fa}`}>
            <div className="group-head" style={vars({ "--hue": `var(${meta.hue})` })}>
              <Icon name={meta.icon} />
              <b>{meta.fa}</b>
              <span>
                {fa(list.length)} ایده · {fa(new Set(list.map((row) => row.topic.key)).size)} موضوع
              </span>
              <i />
            </div>

            {visible.map((row) => {
              const { idea, topic, label, category: cat, family: fam, goal: why } = row;
              const rating = ratingOf<RatingRow>(idea);
              const steps = playbookFor(idea.format);
              const platformStep = PLATFORM_STEPS[idea.platform ?? ""];
              const catMeta = categoryMeta(cat);
              // Every claim here came from one topic; without these links a
              // reader can see the hook but never check it. The idea's own cited
              // post comes first, then the topic's other evidence, so one card
              // can be checked without opening the whole topic.
              const links = evidenceLinks(topic).slice(0, 3);
              const own = idea.source_url
                ? {
                    url: idea.source_url,
                    title: idea.source_title || "منبع این ایده",
                    platform: idea.source_platform || "",
                    label: "منبع این ایده",
                  }
                : null;
              const cites = own
                ? [own, ...links.filter((link) => link.url !== own.url)].slice(0, 4)
                : links;
              const depth = evidenceDepth(topic);
              return (
                <article
                  className="angle-card idea-card"
                  key={`${topic.key}-${idea.platform}-${idea.format}-${idea.id}`}
                  style={vars({ "--hue": `var(--p-${idea.platform ?? "x"})` })}
                >
                  <div className="angle-head">
                    <span className="dot" />
                    <span>
                      {FAMILY[fam].fa} · {FORMAT[idea.format ?? ""] ?? idea.format}
                    </span>
                    <span className="id">{label}</span>
                  </div>

                  <h2 className="angle-hook">{idea.hook}</h2>
                  <p className="angle-body">{idea.angle}</p>
                  <p className="whyline">
                    <b>چرا الان؟</b> {idea.why}
                  </p>

                  {idea.source_quote && idea.source_url ? (
                    <figure className="citation">
                      <blockquote dir="auto">{idea.source_quote}</blockquote>
                      <figcaption>
                        <a
                          href={idea.source_url}
                          target="_blank"
                          rel="noopener noreferrer"
                        >
                          {idea.source_title || "منبع این ایده"}
                        </a>
                        <span>
                          {SOURCES[idea.source_platform ?? ""]?.fa ?? idea.source_platform}
                          {publishedLabel(idea.source_published_at)
                            ? ` · ${publishedLabel(idea.source_published_at)}`
                            : ""}
                        </span>
                      </figcaption>
                    </figure>
                  ) : null}

                  <div className="badges">
                    <span className="chip">
                      <Icon name={SOURCES[idea.platform ?? ""]?.icon ?? "radar.svg"} />
                      {SOURCES[idea.platform ?? ""]?.fa ?? idea.platform}
                    </span>
                    <span className="chip">{FORMAT[idea.format ?? ""] ?? idea.format}</span>
                    <span className="chip">{GOAL[why].fa}</span>
                    <span className="chip">
                      <Icon name={catMeta.icon} />
                      {catMeta.fa}
                    </span>
                    <span className="chip">{fa(row.effort)} دقیقه کار</span>
                    <span className="chip">
                      {fa(depth.count)} شاهد · اطمینان {CONFIDENCE_FA[depth.confidence]}
                    </span>
                  </div>

                  <details className="playbook">
                    <summary>
                      <Icon name="pen" />
                      چطور پیاده کنم؟
                    </summary>
                    <ol>
                      {steps.map((step) => (
                        <li key={step}>{step}</li>
                      ))}
                      {platformStep ? <li>{platformStep}</li> : null}
                    </ol>
                  </details>

                  <div className="angle-foot">
                    {cites.map((link) => (
                      <a
                        className="srclink"
                        key={link.url}
                        href={link.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        title={link.title}
                        aria-label={`منبع ${link.label}: ${link.title}`}
                      >
                        <Icon name={SOURCES[link.platform]?.icon ?? "external"} />
                        {link.label}
                      </a>
                    ))}
                    <div className="heat">
                      <span>کشش</span>
                      <i style={vars({ "--w": `${Math.round(idea.score ?? 0)}%` })} />
                      <b>{fa(Math.round(idea.score ?? 0))}</b>
                    </div>
                    <button
                      type="button"
                      className="btn accent"
                      onClick={() => openStudioFor(topic.key, indexOfIdea(digest, topic.key, idea))}
                    >
                      ساخت متن
                    </button>
                  </div>

                  <div className="rate" role="group" aria-label="این ایده چیست؟">
                    <button
                      type="button"
                      className={`thumb${rating?.verdict === 1 ? " on" : ""}`}
                      aria-pressed={rating?.verdict === 1}
                      onClick={() => rate(idea, topic.key, 1)}
                    >
                      کاربردی
                    </button>
                    <button
                      type="button"
                      className={`thumb${rating?.verdict === -1 ? " on" : ""}`}
                      aria-pressed={rating?.verdict === -1}
                      onClick={() => rate(idea, topic.key, -1)}
                    >
                      ضعیف
                    </button>
                  </div>
                </article>
              );
            })}
            {list.length > visible.length ? (
              <button
                type="button"
                className="btn more-cards"
                onClick={() => setShown((count) => count + CHUNK)}
              >
                {fa(list.length - visible.length)} ایدهٔ دیگر
              </button>
            ) : null}
          </section>
        );
      })}
    </>
  );
}

/** Studio addresses an angle by its position in the topic's angle list. */
function indexOfIdea(digest: Digest, topicKey: string, idea: Idea): number {
  const list = (digest.ideas ?? []).filter((row) => row.topic_key === topicKey);
  const index = list.findIndex((row) => (row.id && idea.id ? row.id === idea.id : row === idea));
  return index >= 0 ? index : 0;
}
