import { useEffect, useRef, useState } from "react";
import { itemKey, writeTranslationCache } from "../lib/api";
import { healthFor } from "../lib/data";
import { ago, avatar, fa, metricText } from "../lib/format";
import { translateDirect } from "../lib/model";
import { GROUPS, SOURCES, STATUS, type SourceMeta } from "../lib/sources";
import { Icon, vars } from "../lib/ui";
import { loadFeed, useApp } from "../state/store";
import type { Digest, FeedItem } from "../lib/types";
import { Masthead, Section } from "./parts";

function statusLabel(key: string, digest: Digest): [string, string] {
  const row = healthFor(digest, key);
  if (row.status === "healthy" && row.fresh === false) return ["کهنه", "warn"];
  return STATUS[row.status] ?? [row.status, ""];
}

export function Feeds() {
  const { digest, counts, navigate } = useApp();
  const total = Object.values(counts).reduce((sum, value) => sum + value, 0);

  return (
    <>
      <Masthead
        kicker="SOURCES · MANABE"
        title={
          <>
            {fa(Object.keys(SOURCES).length)} منبع، <em>یک</em> رادار
          </>
        }
        deck={`${fa(total)} پست ذخیره‌شده. هر منبع را باز کن و پست‌هایش را دوزبانه بخوان.`}
      />
      {GROUPS.map((group) => {
        const rows = Object.entries(SOURCES).filter(([, meta]) => meta.group === group.name);
        return (
          <div key={group.name}>
            <Section
              persian={group.name}
              english={group.en}
              side={`${fa(rows.length)} منبع`}
            />
            <div className="feedgrid">
              {rows.map(([key, meta]) => {
                const [label, tone] = statusLabel(key, digest);
                return (
                  <button
                    type="button"
                    className="tile"
                    key={key}
                    style={vars({ "--hue": `var(${meta.hue})` })}
                    onClick={() => navigate(`feed/${key}`)}
                  >
                    <Icon name={meta.icon} />
                    <b>{meta.fa}</b>
                    <small>
                      <span className={`st ${tone}`} />
                      {label} · {fa(counts[key] ?? 0)} پست
                    </small>
                  </button>
                );
              })}
            </div>
          </div>
        );
      })}
    </>
  );
}

function Post({
  item,
  meta,
  source,
}: {
  item: FeedItem;
  meta: SourceMeta;
  source: string;
}) {
  const { health, translations, rememberTranslation, toast, openStudioForPost } = useApp();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const key = itemKey(item);
  const text = String(item.text ?? "")
    .replace(/\s*\[(removed|deleted)\]\s*$/gi, "")
    .trim();
  const translated = translations[key] ?? item.tr ?? "";

  const translate = async () => {
    setBusy(true);
    try {
      const value = await translateDirect(item, meta, health);
      writeTranslationCache(key, value);
      rememberTranslation(key, value);
    } catch (error) {
      toast(`ترجمه نشد · ${String(error instanceof Error ? error.message : error).slice(0, 40)}`);
    } finally {
      setBusy(false);
    }
  };

  const compose = () => {
    openStudioForPost({
      key: "post",
      angleIndex: 0,
      label: `${item.author ?? meta.fa} · ${meta.fa}`,
      hook: text.slice(0, 110),
      angle: text,
      why: metricText(item.metrics),
      platform: source,
      topicKey: null,
      quote: text,
      author: item.author ?? meta.fa,
      url: item.url ?? "",
    });
  };

  return (
    <article className="post" style={vars({ "--hue": `var(${meta.hue})` })}>
      <div className="post-head">
        <span className="avatar">{avatar(item.author ?? meta.en)}</span>
        <div className="who">
          <b>{item.author ?? meta.fa}</b>
          <span>
            {ago(item.age)} · {meta.fa}
          </span>
        </div>
        <span className="lang">{item.fa ? "FA" : "EN"}</span>
      </div>
      <button
        type="button"
        className={`post-text${open ? " open" : ""}`}
        dir={item.fa ? "rtl" : "ltr"}
        onClick={() => setOpen((value) => !value)}
      >
        {text}
      </button>
      {translated && !item.fa ? (
        <div className="trad">
          <span className="tl">ترجمه · FA</span>
          <p>{translated}</p>
        </div>
      ) : null}
      <div className="post-foot">
        <button type="button" className="linkbtn" onClick={compose}>
          ساخت متن <span aria-hidden="true">←</span>
        </button>
        {!translated && !item.fa ? (
          <button type="button" className="linkbtn trbtn" onClick={translate} disabled={busy}>
            {busy ? "…" : "ترجمه"}
          </button>
        ) : null}
        {item.url ? (
          <a className="src" href={item.url} target="_blank" rel="noopener">
            منبع اصلی
          </a>
        ) : null}
        <span className="metric" dir="rtl">
          {metricText(item.metrics)}
        </span>
      </div>
    </article>
  );
}

export function FeedView({ feedKey }: { feedKey: string }) {
  const { digest, counts, setCount, health, navigate, translations, rememberTranslation } = useApp();
  const meta = SOURCES[feedKey];
  const [items, setItems] = useState<FeedItem[] | null>(null);
  const [error, setError] = useState("");
  const autoStarted = useRef(false);
  const queue = useRef<Promise<void>>(Promise.resolve());

  const [label, tone] = statusLabel(feedKey, digest);
  const row = healthFor(digest, feedKey);
  const count = counts[feedKey] ?? 0;
  const age = row.newest_age_hours;

  useEffect(() => {
    let cancelled = false;
    setItems(null);
    setError("");
    autoStarted.current = false;
    loadFeed(feedKey)
      .then((data) => {
        if (cancelled) return;
        setItems(data.items ?? []);
        if (typeof data.count === "number") setCount(feedKey, data.count);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : String(err));
      });
    return () => {
      cancelled = true;
    };
  }, [feedKey, setCount]);

  // The first two English posts translate themselves, so the screen is
  // bilingual without a tap. One call at a time: the free provider rate-limits.
  useEffect(() => {
    if (!items || autoStarted.current || !meta || !health.llm) return;
    autoStarted.current = true;
    const jobs = items
      .filter((item) => !item.fa && item.url && item.text)
      .filter((item) => !translations[itemKey(item)] && !item.tr)
      .slice(0, 2);
    for (const item of jobs) {
      queue.current = queue.current.then(async () => {
        try {
          const value = await translateDirect(item, meta, health);
          writeTranslationCache(itemKey(item), value);
          rememberTranslation(itemKey(item), value);
        } catch {
          /* leave the button for a manual retry */
        }
      });
    }
  }, [items, meta, health, translations, rememberTranslation]);

  if (!meta) {
    return (
      <>
        <Masthead kicker="SOURCES" title="این منبع را نمی‌شناسم" deck={feedKey} />
        <button type="button" className="btn accent" onClick={() => navigate("feeds")}>
          بازگشت
        </button>
      </>
    );
  }

  const translated = (items ?? []).filter(
    (item) => translations[itemKey(item)] ?? item.tr
  ).length;

  return (
    <>
      <div className="feed-title" style={vars({ "--hue": `var(${meta.hue})` })}>
        <span className="badge">
          <Icon name={meta.icon} />
        </span>
        <div>
          <h2>{meta.fa}</h2>
          <p>
            <span className={`st ${tone}`} />
            {label} · {fa(count)} پست
            {typeof age === "number"
              ? ` · تازه‌ترین ${fa(age < 1 ? "کمتر از ۱" : Math.round(age))} ساعت پیش`
              : ""}
            {translated ? ` · ${fa(translated)} ترجمه` : ""}
          </p>
        </div>
        <button
          type="button"
          className="icobtn"
          style={{ marginInlineStart: "auto" }}
          aria-label="بازگشت"
          onClick={() => navigate("feeds")}
        >
          <Icon name="close.svg" />
        </button>
      </div>

      {error ? <p className="note">این منبع باز نشد: {error}</p> : null}
      {!items && !error ? (
        <>
          <div className="skel" />
          <div className="skel" />
          <div className="skel" />
        </>
      ) : null}
      {items && !items.length ? (
        <p className="note">در این پنجره چیزی از این منبع ذخیره نشده است.</p>
      ) : null}
      <div>
        {(items ?? []).map((item, index) => (
          <Post
            key={`${itemKey(item)}-${index}`}
            item={item}
            meta={meta}
            source={feedKey}
          />
        ))}
      </div>
    </>
  );
}
