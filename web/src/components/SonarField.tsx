import { useEffect, useRef } from "react";

interface Ring {
  x: number;
  y: number;
  born: number;
}

const MAX_DPR = 2;
const TAU = Math.PI * 2;

const OPTIONS = {
  spacing: 26,
  dotRadius: 1.4,
  baseOpacity: 0.3,
  speed: 190,
  ringWidth: 90,
  amplitude: 2.2,
  pingEvery: 3.2,
  maxRings: 5,
};

/**
 * SonarGrid (21st.dev) ported to a plain fixed layer: a dot field where every
 * ambient ping sends a wavefront that lights the dots it crosses. It idles when
 * no ring is alive, pauses in hidden tabs, and under `prefers-reduced-motion`
 * it paints the still grid once. Taps anywhere in the page seed a ring.
 */
export function SonarField() {
  const host = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const wrap = host.current;
    const canvas = canvasRef.current;
    if (!wrap || !canvas) return;
    let ctx: CanvasRenderingContext2D | null = null;
    try {
      ctx = canvas.getContext("2d");
    } catch {
      // jsdom has no canvas: the layer simply stays empty in unit tests.
      return;
    }
    if (!ctx) return;

    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
    // Decoration only. A ping fired every 3.2s and a ring lived ~5s, so the loop
    // never idled: a phone redrew ~540 dots at 60fps the whole session for a
    // background. Touch screens and reduced motion now get one still frame.
    const animate = window.matchMedia("(pointer: fine) and (min-width: 1024px)");
    const still = () => reduced.matches || !animate.matches;
    const rings: Ring[] = [];
    let width = 0;
    let height = 0;
    let raf = 0;
    let timer = 0;
    let stroke = "";
    let nextPing = performance.now() + OPTIONS.pingEvery * 1000;
    let seeded = false;

    const readColor = () => {
      const value = getComputedStyle(canvas).color;
      if (value) stroke = value;
    };

    const addRing = (x: number, y: number, born: number) => {
      rings.push({ x, y, born });
      while (rings.length > OPTIONS.maxRings) rings.shift();
    };

    const draw = (now: number) => {
      const o = OPTIONS;
      const lifetime = (Math.hypot(width, height) + o.ringWidth) / o.speed;
      for (let i = rings.length - 1; i >= 0; i--) {
        const ring = rings[i];
        if (ring && (now - ring.born) / 1000 >= lifetime) rings.splice(i, 1);
      }
      const live = rings.map((ring) => {
        const age = (now - ring.born) / 1000;
        const radius = age * o.speed;
        return { x: ring.x, y: ring.y, radius, reach: radius + o.ringWidth, fade: 1 - age / lifetime };
      });

      ctx.clearRect(0, 0, width, height);
      ctx.fillStyle = stroke;

      const cols = Math.ceil(width / o.spacing) + 1;
      const rows = Math.ceil(height / o.spacing) + 1;
      const offsetX = (width - (cols - 1) * o.spacing) / 2;
      const offsetY = (height - (rows - 1) * o.spacing) / 2;

      const hot: number[] = [];
      ctx.globalAlpha = o.baseOpacity;
      ctx.beginPath();
      for (let i = 0; i < cols; i++) {
        const cx = offsetX + i * o.spacing;
        for (let j = 0; j < rows; j++) {
          const cy = offsetY + j * o.spacing;
          let energy = 0;
          for (const ring of live) {
            if (Math.abs(cx - ring.x) > ring.reach || Math.abs(cy - ring.y) > ring.reach) continue;
            const dist = Math.abs(Math.hypot(cx - ring.x, cy - ring.y) - ring.radius);
            if (dist >= o.ringWidth) continue;
            const t = 1 - dist / o.ringWidth;
            const k = t * t * (3 - 2 * t) * ring.fade;
            if (k > energy) energy = k;
          }
          if (energy < 0.01) {
            ctx.moveTo(cx + o.dotRadius, cy);
            ctx.arc(cx, cy, o.dotRadius, 0, TAU);
          } else {
            hot.push(cx, cy, energy);
          }
        }
      }
      ctx.fill();

      for (let k = 0; k < hot.length; k += 3) {
        const energy = hot[k + 2] ?? 0;
        ctx.globalAlpha = o.baseOpacity + (1 - o.baseOpacity) * energy;
        ctx.beginPath();
        ctx.arc(hot[k] ?? 0, hot[k + 1] ?? 0, o.dotRadius * (1 + o.amplitude * energy), 0, TAU);
        ctx.fill();
      }
      ctx.globalAlpha = 1;
    };

    const resize = () => {
      const rect = wrap.getBoundingClientRect();
      width = Math.max(1, Math.round(rect.width || window.innerWidth));
      height = Math.max(1, Math.round(rect.height || window.innerHeight));
      const dpr = Math.min(window.devicePixelRatio || 1, MAX_DPR);
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      if (!seeded) {
        seeded = true;
        readColor();
        if (!still()) {
          addRing(width * 0.62, height * 0.3, performance.now() - 600);
        }
      }
      draw(performance.now());
    };

    const scheduleIdle = (delay: number) => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => wake(performance.now()), Math.max(16, delay));
    };

    const tick = (now: number) => {
      raf = 0;
      if (document.hidden) return;
      if (still()) {
        rings.length = 0;
        draw(now);
        return;
      }
      if (now >= nextPing) {
        addRing(width * (0.15 + Math.random() * 0.7), height * (0.15 + Math.random() * 0.6), now);
        nextPing = now + OPTIONS.pingEvery * 1000;
      }
      draw(now);
      if (rings.length > 0) raf = requestAnimationFrame(tick);
      else scheduleIdle(nextPing - now);
    };

    function wake(now = performance.now()) {
      if (raf) return;
      window.clearTimeout(timer);
      if (now >= nextPing) nextPing = now;
      raf = requestAnimationFrame(tick);
    }

    const onPointer = (event: PointerEvent) => {
      if (still()) return;
      addRing(event.clientX, event.clientY, performance.now());
      wake();
    };
    const onVisibility = () => {
      if (!document.hidden) wake();
    };
    const onTheme = () => {
      readColor();
      wake();
    };

    readColor();
    resize();

    const observer = new ResizeObserver(resize);
    observer.observe(wrap);
    const themeObserver = new MutationObserver(onTheme);
    themeObserver.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-theme", "class", "style"],
    });

    window.addEventListener("pointerdown", onPointer, { passive: true });
    document.addEventListener("visibilitychange", onVisibility);
    reduced.addEventListener("change", onTheme);
    animate.addEventListener("change", onTheme);
    wake();

    return () => {
      observer.disconnect();
      themeObserver.disconnect();
      window.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("visibilitychange", onVisibility);
      reduced.removeEventListener("change", onTheme);
      animate.removeEventListener("change", onTheme);
      cancelAnimationFrame(raf);
      window.clearTimeout(timer);
    };
  }, []);

  return (
    <div className="sonar" ref={host} aria-hidden="true">
      <canvas ref={canvasRef} />
    </div>
  );
}
