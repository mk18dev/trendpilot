import { useEffect, useMemo, useRef, useState } from "react";
import { anglesFor } from "../lib/data";
import {
  limitsFor,
  localDraft,
  trimToLimit,
  trimTweet,
  tweetParts,
  usableAnswer,
} from "../lib/compose";
import { composeDirect } from "../lib/model";
import { fa } from "../lib/format";
import { FORMAT, SOURCES, STANCE } from "../lib/sources";
import { Icon } from "../lib/ui";
import { useApp } from "../state/store";
import { Masthead } from "./parts";

type Badge = "DRAFT" | "MODEL…" | "MODEL" | "EDITED";

const cache = new Map<string, string>();
const PLATFORMS: [string, string][] = [
  ["x", "X"],
  ["linkedin", "LinkedIn"],
  ["telegram", "Telegram"],
  ["instagram", "Instagram"],
];
const TONES: [string, string][] = [
  ["analytic", "تحلیلی"],
  ["story", "روایی"],
  ["check", "چک‌لیست"],
  ["ask", "پرسشی"],
];
const LENGTHS: [string, string][] = [
  ["short", "کوتاه"],
  ["mid", "متوسط"],
  ["long", "بلند"],
];

export function Studio() {
  const { digest, content, health, source, setSource, draft, setDraft, bumpSeed, setSheet, toast } =
    useApp();
  const [text, setText] = useState("");
  const [badge, setBadge] = useState<Badge>("DRAFT");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const keyed = useRef("");

  const list = anglesFor(digest, content, source.topicKey);
  const index = Math.min(source.angleIndex, Math.max(0, list.length - 1));

  const body = useMemo(
    () => ({
      hook: source.hook,
      angle: source.angle,
      why: source.why,
      quote: source.quote,
      author: source.author,
      source: SOURCES[source.platform]?.fa ?? source.platform,
      url: source.url,
      platform: draft.platform,
      tone: draft.tone,
      length: draft.length,
      seed: draft.seed,
    }),
    [source, draft]
  );

  // What the user picked, not the model variation: a new seed must not wipe text.
  const key = [
    source.topicKey ?? source.url ?? source.hook,
    source.angleIndex,
    draft.platform,
    draft.tone,
    draft.length,
  ].join("|");

  useEffect(() => {
    if (keyed.current === key) return;
    keyed.current = key;
    const hit = cache.get(key);
    if (hit) {
      setText(hit);
      setBadge("MODEL");
      setNote("نسخهٔ ساخته‌شده با مدل، از حافظهٔ همین نشست.");
      return;
    }
    setText(localDraft(body));
    setBadge("DRAFT");
    setNote("");
  }, [key, body]);

  const limit = limitsFor(draft.platform, draft.length);
  const thread = draft.platform === "x";
  const parts = thread ? tweetParts(text) : [];
  const chars = [...text].length;
  // A thread is measured per tweet, not as one block: five tweets of 180
  // characters is a valid thread, not a 900-character overflow.
  const longest = parts.length ? Math.max(...parts.map((row) => [...row].length)) : chars;
  const over = thread ? longest > 280 : chars > limit;

  const generate = async () => {
    if (!health.llm) {
      toast("مدل روی این نسخه فعال نیست؛ پیش‌نویس ساختاری می‌ماند");
      return;
    }
    setBusy(true);
    setBadge("MODEL…");
    setNote("");
    try {
      const answer = await composeDirect({ ...body, seed: draft.seed + 1 }, health);
      if (!usableAnswer(answer.text, thread ? 1500 : limit)) {
        throw new Error("پاسخ مدل قابل استفاده نبود");
      }
      const next = thread
        ? tweetParts(answer.text)
            .slice(0, 8)
            .map((row) => trimTweet(row, 280))
            .join("\n\n——\n\n")
        : trimToLimit(answer.text, Math.round(limit * 1.6));
      if (thread && tweetParts(next).length < 2) throw new Error("مدل رشته نساخت");
      cache.set(key, next);
      setText(next);
      setBadge("MODEL");
      setNote("خروجی مدل؛ پیش از انتشار یک بار با چشم خودت بخوان.");
    } catch (error) {
      setBadge("DRAFT");
      setNote(`مدل جواب نداد (${String(error instanceof Error ? error.message : error).slice(0, 40)})؛ پیش‌نویس ساختاری مانده است.`);
    } finally {
      setBusy(false);
    }
  };

  const pickAngle = (next: number) => {
    const row = list[next];
    if (!row) return;
    setSource({
      ...source,
      angleIndex: next,
      hook: row.hook ?? source.hook,
      angle: row.angle ?? source.angle,
      why: row.why_now ?? source.why,
      platform: row.platform ?? source.platform,
    });
    setDraft({ platform: row.platform ?? draft.platform });
  };

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      toast("کپی شد");
    } catch {
      toast("کپی نشد");
    }
  };

  const download = () => {
    const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
    const anchor = document.createElement("a");
    anchor.href = URL.createObjectURL(blob);
    anchor.download = `radar-${draft.platform}-${digest.date ?? "post"}.txt`;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(() => URL.revokeObjectURL(anchor.href), 4000);
  };

  const resetDraft = () => {
    setText(localDraft(body));
    setBadge("DRAFT");
    setNote("پیش‌نویس ساختاری بازگردانده شد.");
  };

  return (
    <>
      <Masthead
        kicker="STUDIO · COMPOSE"
        title={
          <>
            از زاویه تا <em>پست</em>
          </>
        }
        deck="منبع و زاویه را انتخاب کن؛ اول یک پیش‌نویس واقعی می‌بینی، بعد اگر خواستی مدل همان را بازنویسی می‌کند. متن قابل ویرایش است."
      />

      <div className="panel">
        <label>SOURCE · منبع</label>
        <div className="sourcecard">
          <div className="quote">
            <b>{source.hook}</b>
            <span>
              {source.label}
              {source.author ? ` · ${source.author}` : ""}
            </span>
          </div>
          <button type="button" className="btn ghost sm" onClick={() => setSheet(true)}>
            تغییر
          </button>
        </div>
        {source.angle ? (
          <p className="note anglebrief">
            <b>زاویهٔ اجرا:</b> {source.angle}
          </p>
        ) : null}
      </div>

      {list.length ? (
        <div className="panel">
          <label>
            ANGLE · زاویه <span className="lblnote">{fa(list.length)} ایده برای این موضوع</span>
          </label>
          <div className="angles">
            {list.map((row, k) => {
              const format = FORMAT[row.format ?? ""] ?? STANCE[row.stance ?? ""] ?? "زاویه";
              const place = SOURCES[row.platform ?? ""]?.fa ?? row.platform ?? "";
              return (
                <button
                  type="button"
                  key={`${row.id ?? row.stance ?? k}`}
                  className={`angleopt${k === index ? " on" : undefined}`}
                  aria-pressed={k === index}
                  aria-label={`${format} · ${place}`}
                  title={row.hook}
                  onClick={() => pickAngle(k)}
                >
                  <span>{format}</span>
                  <b>{place}</b>
                </button>
              );
            })}
          </div>
        </div>
      ) : null}

      <div className="panel">
        <label>PLATFORM · مقصد</label>
        <div className="seg">
          {PLATFORMS.map(([value, label]) => (
            <button
              type="button"
              key={value}
              className={draft.platform === value ? "on" : undefined}
              aria-pressed={draft.platform === value}
              onClick={() => setDraft({ platform: value })}
            >
              {label}
            </button>
          ))}
        </div>

        <label style={{ marginTop: 14 }}>TONE · لحن</label>
        <div className="seg">
          {TONES.map(([value, label]) => (
            <button
              type="button"
              key={value}
              className={draft.tone === value ? "on" : undefined}
              aria-pressed={draft.tone === value}
              onClick={() => setDraft({ tone: value })}
            >
              {label}
            </button>
          ))}
        </div>

        <label style={{ marginTop: 14 }}>LENGTH · طول</label>
        <div className="seg">
          {LENGTHS.map(([value, label]) => (
            <button
              type="button"
              key={value}
              className={draft.length === value ? "on" : undefined}
              aria-pressed={draft.length === value}
              onClick={() => setDraft({ length: value })}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className="outpanel">
        <div className="outhead">
          <b>خروجی</b>
          <span className={`tag${badge === "DRAFT" ? "" : " llm"}`}>{badge}</span>
          <span>{SOURCES[draft.platform]?.fa ?? ""}</span>
          <span className={`cnt${over ? " over" : ""}`}>
            {thread
              ? `${fa(longest)} نویسهٔ بلندترین توییت · ${fa(Math.max(1, parts.length))} توییت`
              : `${fa(chars)} / ${fa(limit)}`}
          </span>
        </div>

        <textarea
          id="out"
          className="outtext"
          dir="rtl"
          value={text}
          spellCheck={false}
          aria-label="متن پست"
          onChange={(event) => {
            setText(event.target.value);
            setBadge("EDITED");
          }}
        />

        {over ? (
          <p className="note warn-note">
            {thread
              ? `بلندترین توییت ${fa(longest - 280)} نویسه از سقف ۲۸۰ بیشتر است.`
              : `از سقف این پلتفرم ${fa(chars - limit)} نویسه بیشتر است.`}
            <button
              type="button"
              className="linkbtn"
              onClick={() => {
                setText(
                  thread
                    ? tweetParts(text).map((row) => trimTweet(row, 280)).join("\n\n——\n\n")
                    : trimToLimit(text, limit)
                );
                setBadge("EDITED");
                toast(thread ? "هر توییت به سقف ۲۸۰ نویسه کوتاه شد" : "به سقف پلتفرم کوتاه شد");
              }}
            >
              کوتاه کن
            </button>
          </p>
        ) : null}

        {note ? <p className="note outnote">{note}</p> : null}

        <div className="outfoot">
          <button type="button" className="btn accent" onClick={generate} disabled={busy}>
            <Icon name="spark.svg" />
            {busy ? "در حال ساخت…" : badge === "MODEL" ? "بازسازی با مدل" : "ساخت با مدل"}
          </button>
          <button type="button" className="btn ghost" onClick={copy}>
            کپی
          </button>
          <button type="button" className="btn ghost" onClick={download}>
            دانلود
          </button>
          <button type="button" className="btn ghost" onClick={resetDraft}>
            پیش‌نویس
          </button>
          <button type="button" className="btn ghost" onClick={bumpSeed} title="نسخهٔ بعدی متفاوت نوشته می‌شود">
            تنوع
          </button>
        </div>
      </div>

      <p className="note">
        پیش‌نویس ساختاری فقط از متن همین زاویه و تیتر منبع ساخته می‌شود؛ عدد یا نقل‌قول تازه اضافه
        نمی‌کند. «ساخت با مدل» همان را با زبان طبیعی بازنویسی می‌کند و ۲۰ تا ۶۰ ثانیه طول می‌کشد.
      </p>
    </>
  );
}
