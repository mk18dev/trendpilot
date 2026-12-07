import { useMemo } from "react";
import { anglesFor, faTitle, freshLine, freshStats, topicByKey } from "../lib/data";
import { fa, num } from "../lib/format";
import { ALIAS, FORMAT, SOURCES } from "../lib/sources";
import { Icon, Reveal, useCountUp, vars } from "../lib/ui";
import { useApp } from "../state/store";
import type { Topic } from "../lib/types";
import { Masthead, Section } from "./parts";

function Ticker() {
  const { digest } = useApp();
  const items = (digest.topics ?? []).map((topic) => (
    <span key={topic.key}>
      <b>{fa(Math.round(topic.score ?? 0))}</b>
      <em>{String(topic.fa ?? topic.label ?? "").slice(0, 46)}</em>
      <i />
    </span>
  ));
  return (
    <div className="ticker" aria-hidden="true">
      <div className="tk">
        <div className="tk-set">{items}</div>
        <div className="tk-set">{items}</div>
      </div>
    </div>
  );
}

function SourceRail() {
  const { digest, counts, navigate } = useApp();
  return (
    <div className="srcline">
      {Object.entries(SOURCES).map(([key, meta]) => {
        const row = (digest.sources ?? []).find(
          (source) => source.key === key || source.key === ALIAS[key]
        );
        const stale = row?.status === "healthy" && row.fresh === false;
        const tone = stale ? "warn" : row?.status === "healthy" ? "ok" : row ? "warn" : "";
        const label = stale ? "کهنه" : row?.status === "healthy" ? "سالم" : "نامشخص";
        const hours = row?.newest_age_hours;
        const age =
          hours === null || hours === undefined
            ? ""
            : hours < 1
              ? "الان"
              : hours < 24
                ? `${fa(Math.round(hours))} ساعت`
                : `${fa(Math.round(hours / 24))} روز`;
        return (
          <button
            key={key}
            type="button"
            className="srccard"
            style={vars({ "--hue": `var(${meta.hue})` })}
            title={`${label}${age ? ` · تازه‌ترین ${age} پیش` : ""}`}
            onClick={() => navigate(`feed/${key}`)}
          >
            <Icon name={meta.icon} />
            <b>{meta.fa}</b>
            <small>
              <i className={`st ${tone}`} />
              {fa(counts[key] ?? 0)}
              {age ? ` · ${age}` : ""}
            </small>
          </button>
        );
      })}
    </div>
  );
}

function Stat({ value, label, grouped }: { value: number; label: string; grouped?: boolean }) {
  const shown = useCountUp(value);
  return (
    <div className="stat">
      <b>{grouped ? num(value) : shown}</b>
      <span>{label}</span>
    </div>
  );
}

function TopicRow({ topic, index }: { topic: Topic; index: number }) {
  const { content, openStudioFor } = useApp();
  const lift = Math.round(topic.lift ?? 0);
  const hot = lift >= 2 && lift <= 20;
  const evidence = topic.evidence ?? [];
  const oldest = evidence.reduce((max, row) => Math.max(max, row.age_hours ?? 0), 0);
  return (
    <li className="topic">
      <span className="n">{String(index + 1).padStart(2, "0")}</span>
      <button type="button" className="topic-link" onClick={() => openStudioFor(topic.key)}>
        <h3>{faTitle(content, topic)}</h3>
        <span className="meta">
          <span className="chip">{fa(topic.post_count ?? 0)} پست</span>
          {evidence.length ? <span className="chip">{fa(evidence.length)} شاهد</span> : null}
          <span className="chip">{fa((topic.platforms ?? []).length)} منبع</span>
          {hot ? <span className="chip hot">{fa(lift)}× جهش</span> : null}
          {oldest >= 48 ? <span className="chip age">{fa(Math.round(oldest / 24))} روز</span> : null}
        </span>
      </button>
      <div className="sc" style={vars({ "--s": Math.round(topic.score ?? 0) })}>
        {fa(Math.round(topic.score ?? 0))}
        <small>از ۱۰۰</small>
      </div>
    </li>
  );
}

export function Today() {
  const { digest, content, openStudioFor } = useApp();
  const picks = digest.picks ?? [];
  const topics = digest.topics ?? [];
  const stats = digest.stats ?? {};
  const hero = picks[0];

  const heroData = useMemo(() => {
    if (!hero) return null;
    return {
      topic: topicByKey(digest, hero.topic_key),
      angle: anglesFor(digest, content, hero.topic_key)[0],
    };
  }, [hero, digest, content]);

  if (!hero) {
    return (
      <>
        <Masthead kicker="TODAY" title="هنوز چیزی برای امروز نیست" deck="داده‌ای ذخیره نشده است." />
        <p className="note">اولین اجرا را با python -m trendpilot digest بساز.</p>
      </>
    );
  }

  const heroTopic = heroData?.topic ?? null;
  const heroAngle = heroData?.angle;
  const heroHook = heroAngle?.hook ?? hero.hook ?? "";
  const heroBody = heroAngle?.angle ?? hero.angle ?? "";
  const heroWhy = heroAngle?.why_now ?? hero.why ?? "";
  const evidence = (heroTopic?.evidence ?? [])[0];
  const platform = SOURCES[hero.platform ?? ""] ?? null;
  const confidence = hero.confidence ?? digest.engine?.confidence ?? "";
  const confidenceFa = confidence === "high" ? "بالا" : confidence === "low" ? "کم" : "متوسط";
  const line = freshLine(freshStats(digest));

  return (
    <>
      <Masthead
        kicker="TODAY · EMROOZ"
        title={
          <>
            <em>{fa(picks.length)}</em> روایت برای امروز
          </>
        }
        deck={`از ${num(stats.items_window ?? 0)} پست در ${fa(
          Object.keys(SOURCES).length
        )} منبع، این‌ها بیشترین کشش را دارند.`}
      />
      <Ticker />

      <Reveal>
        <section className="hero">
          <div className="hero-top">
            <span className="num">۰۱</span>
            <span>انتخاب امروز</span>
            <span className="plat">
              <Icon name={platform?.icon ?? "radar.svg"} />
              {platform?.fa ?? hero.platform} · {FORMAT[hero.format ?? ""] ?? hero.format}
            </span>
          </div>
          {hero.topic_fa ? <span className="picked-topic">{hero.topic_fa}</span> : null}
          <h2>{heroHook}</h2>
          <p className="angle">{heroBody}</p>
          <div className="hero-foot">
            <div className="ring" style={vars({ "--v": Math.round(hero.score ?? 0) })}>
              <div>
                <b>{fa(Math.round(hero.score ?? 0))}</b>
                <span>امتیاز</span>
              </div>
            </div>
            <div className="hero-meta">
              <span className="strong">اطمینان {confidenceFa}</span>
              <span>{heroWhy}</span>
            </div>
          </div>
          <div className="hero-foot" style={{ borderTop: 0, paddingTop: 0, marginTop: 10 }}>
            <div className="hero-meta">
              <span>
                {evidence
                  ? `${evidence.author ?? ""} · ${SOURCES[evidence.platform]?.fa ?? ""}`
                  : ""}
              </span>
            </div>
            <div className="hero-actions">
              <button
                type="button"
                className="btn ghost sm"
                onClick={() => {
                  if (evidence?.url) window.open(evidence.url, "_blank", "noopener");
                }}
              >
                منبع
              </button>
              <button
                type="button"
                className="btn accent"
                onClick={() => openStudioFor(hero.topic_key ?? "")}
              >
                ساخت متن
              </button>
            </div>
          </div>
        </section>
      </Reveal>

      <div className="stats">
        <Stat value={stats.items_window ?? 0} label="POSTS · پست" grouped />
        <Stat value={stats.topics ?? 0} label="TOPICS · موضوع" />
        <Stat value={stats.ideas ?? 0} label="ANGLES · زاویه" />
      </div>
      {line.text ? (
        <p className={`freshline${line.stale ? " thin" : ""}`}>
          {line.text.split(" · ").map((bit, i) => (
            <span key={`${bit}-${i}`}>
              {i > 0 ? <i>·</i> : null}
              {bit}
            </span>
          ))}
        </p>
      ) : null}

      <Section persian="دو انتخاب دیگر" english="MORE PICKS" side="همه با زاویه‌ی مشخص" />
      <div className="rail">
        {picks.slice(1).map((pick, index) => {
          const angle = anglesFor(digest, content, pick.topic_key)[0];
          const label = pick.topic_fa ?? faTitle(content, topicByKey(digest, pick.topic_key));
          return (
            <button
              type="button"
              className="pickcard"
              key={pick.id ?? `${pick.topic_key}-${index}`}
              style={vars({ "--hue": `var(--p-${pick.platform})` })}
              onClick={() => openStudioFor(pick.topic_key ?? "")}
            >
              <span className="row1">
                <span className="rank">{String(index + 2).padStart(2, "0")}</span> ·{" "}
                {SOURCES[pick.platform ?? ""]?.fa ?? pick.platform} ·{" "}
                {FORMAT[pick.format ?? ""] ?? pick.format}
              </span>
              {label ? <span className="picked-topic">{label}</span> : null}
              <h3>{angle?.hook ?? pick.hook}</h3>
              <p className="why">{angle?.angle ?? pick.angle}</p>
              <div className="heat">
                <span>کشش</span>
                <i style={vars({ "--w": `${Math.round(pick.score ?? 0)}%` })} />
                <b>{fa(Math.round(pick.score ?? 0))}</b>
              </div>
            </button>
          );
        })}
      </div>

      <Section persian="موضوع‌های داغ" english="TRENDING" side={`${fa(topics.length)} موضوع`} />
      <ol className="topics">
        {topics.map((topic, index) => (
          <TopicRow key={topic.key} topic={topic} index={index} />
        ))}
      </ol>

      <Section
        persian="منابع زیر نظر"
        english="LIVE SOURCES"
        side={`${fa(Object.keys(SOURCES).length)} منبع`}
      />
      <SourceRail />
    </>
  );
}
