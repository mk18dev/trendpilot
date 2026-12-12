import type { Metric } from "./types";

const FA_DIGITS = "۰۱۲۳۴۵۶۷۸۹";

/** Latin digits and separators become the Persian forms the app writes itself. */
export function fa(value: unknown): string {
  return String(value ?? "")
    .replace(/\d/g, (d) => FA_DIGITS[Number(d)] ?? d)
    .replace(/,/g, "٬");
}

/** A grouped number in Persian digits: 2٬637. */
export function num(value: unknown): string {
  return fa(Math.round(Number(value) || 0).toLocaleString("en-US"));
}

/** Compact counts, because 12.4 هزار reads faster than 12,400. */
export function count(value: unknown): string {
  const n = Math.round(Number(value) || 0);
  if (n >= 1e6) return fa((n / 1e6).toFixed(n >= 1e7 ? 0 : 1).replace(".", "٫")) + " میلیون";
  if (n >= 1e3) return fa((n / 1e3).toFixed(n >= 1e4 ? 0 : 1).replace(".", "٫")) + " هزار";
  return fa(n);
}

export function ago(hours: unknown): string {
  const v = Number(hours) || 0;
  if (v < 1) return "همین حالا";
  if (v < 24) return fa(Math.round(v)) + " ساعت پیش";
  const d = Math.round(v / 24);
  return d === 1 ? "دیروز" : fa(d) + " روز پیش";
}

/** One engagement label, whichever metric this platform reports. */
export function metricText(metric?: Metric | null): string {
  const m = metric || {};
  const v = m.views || m.likes || m.score || m.stars || m.votes || m.engagement || 0;
  if (!v) return "";
  const label = m.views ? "بازدید" : m.likes ? "لایک" : m.stars ? "ستاره" : m.votes ? "رأی" : "تعامل";
  return `${label} ${count(v)}`;
}

export function avatar(name: unknown): string {
  const clean = String(name || "?")
    .replace(/[^\p{L}\p{N} ]/gu, " ")
    .trim();
  const parts = clean.split(/\s+/).filter(Boolean);
  const one = parts[0] ?? "";
  const two = parts[1] ?? "";
  const ini = parts.length > 1 ? one.slice(0, 1) + two.slice(0, 1) : clean.slice(0, 2);
  return ini.toUpperCase();
}

export function englishKicker(iso: string | undefined): string {
  const date = iso ? new Date(`${iso}T12:00:00Z`) : new Date();
  const days = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"];
  const months = [
    "JAN",
    "FEB",
    "MAR",
    "APR",
    "MAY",
    "JUN",
    "JUL",
    "AUG",
    "SEP",
    "OCT",
    "NOV",
    "DEC",
  ];
  if (Number.isNaN(date.getTime())) return "";
  const day = days[date.getUTCDay()] ?? "";
  const month = months[date.getUTCMonth()] ?? "";
  return `${day} · ${String(date.getUTCDate()).padStart(2, "0")} ${month} ${date.getUTCFullYear()}`;
}

export function ageLabel(hours: number | null | undefined): string {
  if (hours === null || hours === undefined) return "";
  if (hours < 1) return "الان";
  if (hours < 24) return `${fa(Math.round(hours))} ساعت`;
  return `${fa(Math.round(hours / 24))} روز`;
}

/**
 * A citation is only checkable if it says when it was published. The source
 * gives UTC; the reader reads Persian. An invalid or empty value returns ""
 * instead of "Invalid Date" on the card.
 */
export function publishedLabel(iso: string | null | undefined): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  try {
    return new Intl.DateTimeFormat("fa-IR", { dateStyle: "medium" }).format(date);
  } catch {
    return date.toISOString().slice(0, 10);
  }
}

export function shouldReduceMotion(): boolean {
  return Boolean(
    typeof window !== "undefined" &&
      window.matchMedia &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}
