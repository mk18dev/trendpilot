import { useCallback, useEffect, useRef, useState } from "react";

/**
 * SplashKit (v1.1) ported to TrendPilot.
 *
 * Contract: docs/SPLASH.md mirrors the numbers in the article-finder kit.
 * Timing is fixed and must not be changed without updating the tests:
 *   6s first visit, 3s later in the same session, 600ms under reduced motion,
 *   320ms fade-out before the node leaves the DOM.
 * The bar is indeterminate on purpose: no percent, no "step x of y".
 */

const STAGES = ["بارگذاری نشان‌ها", "آماده‌سازی فونت", "آماده‌سازی رادار"] as const;

export type SplashProps = {
  logo?: string;
  brand?: string;
  brandAccent?: string;
  tagline?: string;
  /** sessionStorage key; unique per product. */
  storageKey?: string;
  /** Test hook: pretend the visitor already saw the splash. */
  seenBefore?: () => boolean;
};

const FIRST_VISIT = 6000;
const SAME_SESSION = 3000;
const REDUCED = 600;
const FADE = 320;

function prefersReduced(): boolean {
  try {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch {
    return false;
  }
}

export function Splash({
  logo = "./icons/icon-192.png",
  brand = "رادار",
  brandAccent = "ترند",
  tagline = "از هر سیگنال، یک ایدهٔ قابل انتشار",
  storageKey = "trendpilot-boot-seen",
  seenBefore,
}: SplashProps) {
  const [stage, setStage] = useState(0);
  const [ready, setReady] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const [gone, setGone] = useState(false);
  const finished = useRef(false);
  const timers = useRef<number[]>([]);
  const mark = useRef<HTMLDivElement | null>(null);

  const close = useCallback(() => {
    if (finished.current) return;
    finished.current = true;
    try {
      window.sessionStorage.setItem(storageKey, "1");
    } catch {
      /* session storage can be blocked; the splash still has to close */
    }
    setStage(STAGES.length);
    setLeaving(true);
    const wait = prefersReduced() ? 0 : FADE;
    timers.current.push(window.setTimeout(() => setGone(true), wait));
  }, [storageKey]);

  useEffect(() => {
    let alive = true;
    const reduce = prefersReduced();
    const seen =
      seenBefore?.() ??
      (() => {
        try {
          return window.sessionStorage.getItem(storageKey) === "1";
        } catch {
          return false;
        }
      })();
    const dwell = reduce ? REDUCED : seen ? SAME_SESSION : FIRST_VISIT;

    // Closing is scheduled from mount, so a slow image or font can never keep
    // the layer on screen longer than the contract allows.
    timers.current.push(window.setTimeout(close, dwell));

    const image = mark.current?.querySelector("img") ?? null;
    const decoded =
      image && logo
        ? (image.decode ? image.decode().catch(() => undefined) : Promise.resolve()).then(() => {
            if (!alive) return;
            setReady(true);
            if (!finished.current) setStage(1);
          })
        : Promise.resolve().then(() => {
            mark.current?.remove();
          });

    const fonts =
      "fonts" in document && document.fonts?.ready
        ? document.fonts.ready.catch(() => undefined)
        : Promise.resolve();

    void Promise.all([decoded, fonts]).then(() => {
      if (!alive || finished.current) return;
      setStage(2);
    });

    return () => {
      alive = false;
    };
  }, [close, logo, seenBefore, storageKey]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" || event.key === "Enter" || event.key === " ") close();
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("pointerdown", close);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("pointerdown", close);
    };
  }, [close]);

  useEffect(() => () => timers.current.forEach((id) => window.clearTimeout(id)), []);

  if (gone) return null;

  const label = stage >= STAGES.length ? "آماده" : STAGES[stage] ?? STAGES[0];

  return (
    <div
      className="splash"
      role="region"
      aria-label="آماده‌سازی برنامه"
      data-testid="boot-splash"
      data-leaving={leaving ? "true" : "false"}
    >
      <div className="splash-inner">
        <div className="splash-mark" ref={mark}>
          <img
            src={logo}
            alt=""
            width={144}
            height={144}
            decoding="async"
            data-ready={ready ? "true" : "false"}
          />
        </div>

        <div className="splash-copy">
          <p className="splash-brand" aria-hidden="true">
            {brand} {brandAccent ? <span>{brandAccent}</span> : null}
          </p>
          {tagline ? <p className="splash-tagline">{tagline}</p> : null}
        </div>

        <div
          className="splash-progress"
          role="progressbar"
          aria-label="آماده‌سازی برنامه"
          aria-valuetext={label}
        >
          {[8, 12, 16, 20, 16, 12, 8].map((height, index) => (
            <span
              key={`${height}-${index}`}
              aria-hidden="true"
              className="splash-bar"
              style={{ height }}
            />
          ))}
        </div>

        <p className="splash-stage" role="status" aria-live="polite" data-testid="boot-stage">
          {label}
        </p>

        <button
          type="button"
          className="splash-skip"
          data-testid="boot-skip"
          aria-label="رد کردن"
          onClick={close}
        >
          <svg
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.6"
            aria-hidden="true"
          >
            <path d="M6 6l12 12M18 6L6 18" strokeLinecap="round" />
          </svg>
        </button>
      </div>
    </div>
  );
}
