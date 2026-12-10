import { lazy, Suspense, useEffect, useRef } from "react";
import { AppProvider, useApp } from "./state/store";
import { Dock } from "./components/Dock";
import { Feeds, FeedView } from "./components/Feeds";
import { SonarField } from "./components/SonarField";
import { SourceSheet } from "./components/SourceSheet";
import { Today } from "./components/Today";
import { digestAgeDays, lateDigest } from "./lib/data";
import { fa } from "./lib/format";
import { SOURCES } from "./lib/sources";

// The three secondary destinations are split out: a visitor who only reads
// today's digest should not download the angle cards, the composer or settings.
const Ideas = lazy(() => import("./components/Ideas").then((mod) => ({ default: mod.Ideas })));
const Studio = lazy(() => import("./components/Studio").then((mod) => ({ default: mod.Studio })));
const Settings = lazy(() =>
  import("./components/Settings").then((mod) => ({ default: mod.Settings }))
);

function RouteLoading() {
  return (
    <div className="route-loading" role="status" aria-live="polite">
      <span>در حال آوردن این بخش…</span>
    </div>
  );
}

function Shell() {
  const { digest, route, theme, setTheme, offline, toastMessage } = useApp();
  const top = useRef<HTMLElement | null>(null);
  const progress = useRef<HTMLElement | null>(null);
  const staleDays = digestAgeDays(digest);
  const key = route.feed ? `feed/${route.feed}` : route.tab;

  useEffect(() => {
    const paint = () => {
      const root = document.documentElement;
      const max = root.scrollHeight - root.clientHeight;
      const node = progress.current;
      if (node) {
        node.style.transform = `scaleX(${max > 0 ? Math.min(1, root.scrollTop / max) : 0})`;
      }
      top.current?.classList.toggle("scrolled", window.scrollY > 6);
    };
    paint();
    window.addEventListener("scroll", paint, { passive: true });
    return () => window.removeEventListener("scroll", paint);
  }, []);

  const stamp = fa(digest.date_label ?? digest.date ?? "") || "امروز";

  return (
    <>
      <a className="skip-link" href="#view">
        پرش به محتوا
      </a>
      <div className="mesh" aria-hidden="true" />
      <div className="grain" aria-hidden="true" />
      <SonarField />

      <header className="top" id="top" ref={top}>
        <a className="brand" href="#today">
          رادار<i />
        </a>
        <span className="stamp">
          <span className="live" />
          <b>{stamp}</b>
        </span>
        <button
          type="button"
          className="icobtn"
          aria-label="تغییر تم"
          onClick={() => setTheme(theme === "night" ? "day" : "night")}
        >
          <span className="contrast" aria-hidden="true" />
        </button>
      </header>

      <div className={`offline${offline ? " show" : ""}`} role="status">
        آفلاین · آخرین نسخهٔ ذخیره‌شده
      </div>

      {lateDigest(staleDays) ? (
        <div className="stale" role="status">
          <b>دیجست امروز منتشر نشده</b>
          <span>
            آخرین نسخه {fa(staleDays)} روز قدمت دارد؛ زمان‌بند را بررسی کن.
          </span>
        </div>
      ) : null}

      {/* tabIndex -1 makes the skip link move focus, not just the scroll: a
          fragment alone leaves the next Tab back at the top of the page. */}
      <main id="view" className="view enter" key={key} aria-live="polite" tabIndex={-1}>
        <Suspense fallback={<RouteLoading />}>
          {route.feed ? (
            SOURCES[route.feed] ? (
              <FeedView feedKey={route.feed} />
            ) : (
              <Feeds />
            )
          ) : route.tab === "ideas" ? (
            <Ideas />
          ) : route.tab === "feeds" ? (
            <Feeds />
          ) : route.tab === "studio" ? (
            <Studio />
          ) : route.tab === "settings" ? (
            <Settings />
          ) : (
            <Today />
          )}
        </Suspense>
      </main>

      <Dock />
      <SourceSheet />

      <div className={`toast${toastMessage ? " show" : ""}`} role="status">
        {toastMessage}
      </div>
      <i className="scroll-progress" aria-hidden="true" ref={progress} />
    </>
  );
}

export default function App() {
  return (
    <AppProvider>
      <Shell />
    </AppProvider>
  );
}
