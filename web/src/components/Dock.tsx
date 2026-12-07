import { useEffect, useLayoutEffect, useRef } from "react";
import { Icon } from "../lib/ui";
import { useApp } from "../state/store";

const DOCK = [
  { view: "today", label: "امروز", icon: "radar.svg" },
  { view: "ideas", label: "زاویه‌ها", icon: "spark.svg" },
  { view: "feeds", label: "منابع", icon: "grid.svg" },
  { view: "studio", label: "استودیو", icon: "pen.svg" },
  { view: "settings", label: "تنظیمات", icon: "sliders.svg" },
] as const;

export function Dock() {
  const { route, navigate } = useApp();
  const box = useRef<HTMLDivElement | null>(null);
  const pill = useRef<HTMLElement | null>(null);

  const active = route.tab;

  const move = () => {
    const wrap = box.current;
    const marker = pill.current;
    if (!wrap || !marker) return;
    const on = wrap.querySelector<HTMLButtonElement>("button.on");
    if (!on) return;
    const a = on.getBoundingClientRect();
    const b = wrap.getBoundingClientRect();
    marker.style.width = `${a.width}px`;
    marker.style.left = `${a.left - b.left}px`;
  };

  useLayoutEffect(move, [active]);

  useEffect(() => {
    const wrap = box.current;
    if (!wrap) return;
    move();
    const onResize = () => move();
    window.addEventListener("resize", onResize);
    let observer: ResizeObserver | null = null;
    if (typeof ResizeObserver !== "undefined") {
      observer = new ResizeObserver(move);
      observer.observe(wrap);
    }
    if (document.fonts?.ready) void document.fonts.ready.then(move);
    const frame = requestAnimationFrame(() => wrap.closest(".dock")?.classList.add("ready"));
    return () => {
      window.removeEventListener("resize", onResize);
      observer?.disconnect();
      cancelAnimationFrame(frame);
    };
  }, []);

  return (
    <nav className="dock" aria-label="منو">
      <div className="dock-inner" id="dock" ref={box}>
        {DOCK.map((item) => {
          const on = item.view === active;
          return (
            <button
              key={item.view}
              type="button"
              className={on ? "on" : undefined}
              aria-current={on ? "page" : undefined}
              onClick={() => navigate(item.view)}
            >
              <Icon name={item.icon} />
              <span>{item.label}</span>
            </button>
          );
        })}
        <i className="dock-pill" id="dock-pill" aria-hidden="true" ref={pill} />
      </div>
    </nav>
  );
}
