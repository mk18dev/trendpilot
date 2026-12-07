import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { fa } from "./format";
import { ICON_STROKE, IconBody } from "./icons";

/** A real inline SVG: crisp at 15px, tinted by `currentColor`. */
export function Icon({
  name,
  className,
  label,
}: {
  name: string;
  className?: string;
  label?: string;
}) {
  return (
    <svg
      className={className ? `ico ${className}` : "ico"}
      viewBox="0 0 24 24"
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      focusable="false"
      {...ICON_STROKE}
    >
      <IconBody name={name} />
    </svg>
  );
}

export function vars(values: Record<string, string | number>): CSSProperties {
  return values as CSSProperties;
}

/** Persian digits counting up once; reduced-motion jumps straight to the value. */
export function useCountUp(target: number): string {
  const [value, setValue] = useState(0);

  useEffect(() => {
    const reduced =
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches === true;
    if (reduced || target <= 0) {
      setValue(target);
      return;
    }
    let frame = 0;
    const started = performance.now();
    const duration = 900;
    const tick = (now: number) => {
      const progress = Math.min(1, (now - started) / duration);
      setValue(Math.round(target * (1 - Math.pow(1 - progress, 3))));
      if (progress < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [target]);

  return fa(value);
}

/** One reveal wrapper: the CSS transition runs, and a timer un-hides it anyway. */
export function Reveal({
  children,
  delay = 0,
  className,
}: {
  children: ReactNode;
  delay?: number;
  className?: string;
}) {
  const [shown, setShown] = useState(false);
  const ref = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches === true;
    if (reduced) {
      setShown(true);
      return;
    }
    let frame = requestAnimationFrame(() => {
      frame = requestAnimationFrame(() => setShown(true));
    });
    const safety = window.setTimeout(() => setShown(true), 1200);
    return () => {
      cancelAnimationFrame(frame);
      window.clearTimeout(safety);
    };
  }, []);

  return (
    <div
      ref={ref}
      className={`reveal${shown ? " in" : ""}${className ? ` ${className}` : ""}`}
      style={vars({ "--d": `${delay}ms` })}
    >
      {children}
    </div>
  );
}
