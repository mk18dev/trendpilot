import { useState } from "react";
import { downloadFeedback, feedbackCounts, savePerformance } from "../lib/api";
import { healthFor } from "../lib/data";
import { fa, num } from "../lib/format";
import { SOURCES } from "../lib/sources";
import { useApp } from "../state/store";
import { Masthead } from "./parts";

export function Settings() {
  const { digest, counts, health, theme, setTheme, toast } = useApp();
  const [, setVersion] = useState(0);
  const [showForm, setShowForm] = useState(false);
  const [perf, setPerf] = useState({
    platform: "x",
    impressions: 0,
    likes: 0,
    comments: 0,
    shares: 0,
  });

  // A source that answers 200 but whose newest post is days old is not healthy
  // to the reader; the sources tab already says "کهنه" for it.
  const rows = Object.keys(SOURCES).map((key) => healthFor(digest, key));
  const healthy = rows.filter((row) => row.status === "healthy" && row.fresh !== false).length;
  const stale = rows.filter((row) => row.status === "healthy" && row.fresh === false).length;
  const total = num(Object.values(counts).reduce((sum, value) => sum + value, 0));
  const engine = digest.engine ?? {};
  const samples = Number(engine.calibration?.samples ?? engine.feedback_samples ?? 0);
  const confidence =
    engine.confidence === "high" ? "بالا" : engine.confidence === "medium" ? "متوسط" : "کم";
  const feedback = feedbackCounts();

  const exportFeedback = () => {
    const done = downloadFeedback(health.version ?? "");
    toast(done ? "فایل بازخورد ساخته شد" : "هنوز بازخوردی ثبت نشده");
  };

  const addPerformance = () => {
    savePerformance({
      platform: perf.platform,
      posted_at: Math.floor(Date.now() / 1000),
      impressions: Math.max(0, Number(perf.impressions) || 0),
      likes: Math.max(0, Number(perf.likes) || 0),
      comments: Math.max(0, Number(perf.comments) || 0),
      shares: Math.max(0, Number(perf.shares) || 0),
      note: "ثبت از اپ",
    });
    toast("عملکرد ثبت شد؛ با برون‌بری به سرور بفرست");
    setVersion((value) => value + 1);
    setShowForm(false);
  };

  return (
    <>
      <Masthead
        kicker="SETTINGS · TANZIMAT"
        title="تنظیمات"
        deck="وضعیت منابع، بازخورد، نصب روی گوشی و تم."
      />

      <div className="panel">
        <div className="kv">
          <span>منابع سالم</span>
          <span>
            {fa(healthy)} از {fa(Object.keys(SOURCES).length)}
            {stale ? ` · ${fa(stale)} کهنه` : ""}
          </span>
        </div>
        <div className="kv">
          <span>پست ذخیره‌شده</span>
          <span>{total}</span>
        </div>
        <div className="kv">
          <span>آخرین اجرا</span>
          <span>{fa(digest.date_label ?? digest.date ?? "—")}</span>
        </div>
        <div className="kv">
          <span>مدل متن</span>
          <span>{health.llm ? "فعال" : "خاموش · ساختاری"}</span>
        </div>
        <div className="kv" style={{ border: 0 }}>
          <span>نسخه</span>
          <span>{health.version ?? "—"}</span>
        </div>
        <div className="kv" style={{ border: 0 }}>
          <span>کارنامهٔ ممیزی</span>
          <a href="./report" target="_blank" rel="noopener">
            باز کردن
          </a>
        </div>
        <div className="kv" style={{ border: 0 }}>
          <span>حریم خصوصی</span>
          <a href="./privacy">خواندن</a>
        </div>
        <div className="kv" style={{ border: 0 }}>
          <span>شرایط استفاده</span>
          <a href="./terms">خواندن</a>
        </div>
        <div className="kv" style={{ border: 0 }}>
          <span>تماس و حذف نقل‌قول</span>
          <a href="./contact">نوشتن</a>
        </div>
      </div>

      <div className="panel">
        <label>FEEDBACK · بازخورد</label>
        <p className="note">
          هر ضربه روی «کاربردی / ضعیف» و هر عددی که اینجا ثبت کنی، در همین مرورگر می‌ماند.
          «برون‌بری» یک فایل JSON می‌دهد؛ آن را با trendpilot feedback --file وارد کن تا رتبه‌بندی
          فردا با عملکرد واقعی کالیبره شود.
        </p>
        <div className="kv">
          <span>امتیاز ایده‌ها</span>
          <span>{fa(feedback.ratings.length)}</span>
        </div>
        <div className="kv">
          <span>عملکرد ثبت‌شده</span>
          <span>{fa(feedback.performance.length)}</span>
        </div>
        <div className="kv" style={{ border: 0 }}>
          <span>کالیبراسیون فعلی</span>
          <span>
            {fa(samples)} پست · اطمینان {confidence}
          </span>
        </div>
        <div className="fbbtns">
          <button type="button" className="btn accent" onClick={exportFeedback}>
            برون‌بری بازخورد
          </button>
          <button type="button" className="btn" onClick={() => setShowForm((value) => !value)}>
            ثبت عملکرد پست
          </button>
        </div>
        {showForm ? (
          <div id="fb-form">
            <div className="fbgrid">
              <label>
                پلتفرم
                <select
                  value={perf.platform}
                  onChange={(event) => setPerf({ ...perf, platform: event.target.value })}
                >
                  {Object.entries(SOURCES).map(([key, meta]) => (
                    <option value={key} key={key}>
                      {meta.fa}
                    </option>
                  ))}
                </select>
              </label>
              {(
                [
                  ["impressions", "ایمپرشن"],
                  ["likes", "لایک"],
                  ["comments", "کامنت"],
                  ["shares", "شیر"],
                ] as const
              ).map(([field, label]) => (
                <label key={field}>
                  {label}
                  <input
                    type="number"
                    min="0"
                    inputMode="numeric"
                    value={perf[field]}
                    onChange={(event) =>
                      setPerf({ ...perf, [field]: Number(event.target.value) || 0 })
                    }
                  />
                </label>
              ))}
            </div>
            <button type="button" className="btn accent" onClick={addPerformance}>
              ذخیره در صف
            </button>
          </div>
        ) : null}
      </div>

      <div className="panel">
        <label>THEME · تم</label>
        <div className="seg">
          <button
            type="button"
            className={theme === "day" ? "on" : undefined}
            onClick={() => setTheme("day")}
          >
            روشن
          </button>
          <button
            type="button"
            className={theme === "night" ? "on" : undefined}
            onClick={() => setTheme("night")}
          >
            شب
          </button>
        </div>
      </div>
      <p className="note">
        نصب: اندروید ← منوی مرورگر ← افزودن به صفحهٔ خانه. آیفون ← اشتراک‌گذاری ← Add to Home
        Screen. برای نصب باید روی HTTPS باشی.
      </p>
    </>
  );
}
