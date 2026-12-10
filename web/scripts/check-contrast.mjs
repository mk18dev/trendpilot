#!/usr/bin/env node
/**
 * Token contrast gate (WCAG 2.2 AA).
 *
 * The browser audit (axe/Lighthouse) runs with contrast disabled because jsdom
 * cannot composite colors. This script does the arithmetic on the real tokens
 * instead: it parses :root and [data-theme="night"] from app.css and fails if a
 * text token drops below 4.5:1 on the page background.
 */
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const CSS = readFileSync(path.join(HERE, "..", "src", "styles", "app.css"), "utf8");

function tokensFrom(source, selector) {
  const at = source.indexOf(selector);
  if (at < 0) throw new Error(`missing ${selector}`);
  const start = source.indexOf("{", at) + 1;
  const end = source.indexOf("}", start);
  const out = {};
  for (const match of source.slice(start, end).matchAll(/--([\w-]+):\s*([^;]+);/g)) {
    out[match[1]] = match[2].trim();
  }
  return out;
}

const tokens = (selector) => tokensFrom(CSS, selector);

const channels = (hex) => {
  const body = hex.replace("#", "");
  const full = body.length === 3 ? body.split("").map((c) => c + c).join("") : body;
  return [0, 2, 4].map((i) => parseInt(full.slice(i, i + 2), 16) / 255);
};
const linear = (c) => (c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4));
const luminance = (rgb) => 0.2126 * linear(rgb[0]) + 0.7152 * linear(rgb[1]) + 0.0722 * linear(rgb[2]);
const contrast = (fg, bg) => {
  const [hi, lo] = [luminance(channels(fg)), luminance(channels(bg))].sort((a, b) => b - a);
  return (hi + 0.05) / (lo + 0.05);
};

const themes = {
  day: tokens(":root {"),
  night: tokens('[data-theme="night"] {'),
};

const textTokens = ["ink", "ink-2", "muted", "faint", "accent", "ok", "warn"];
const platformTokens = ["p-x", "p-linkedin", "p-instagram", "p-telegram", "p-youtube", "p-reddit", "p-hackernews", "p-github", "p-google_news", "p-google_trends", "p-rss"];

const failures = [];
for (const [name, theme] of Object.entries(themes)) {
  const bg = theme.bg;
  if (!bg?.startsWith("#")) {
    failures.push(`${name}: --bg is not a hex color (${bg})`);
    continue;
  }
  for (const token of [...textTokens, ...platformTokens]) {
    const value = theme[token];
    if (!value?.startsWith("#")) {
      failures.push(`${name}: --${token} is not a hex color (${value})`);
      continue;
    }
    const ratio = contrast(value, bg);
    const ok = ratio >= 4.5;
    if (!ok) failures.push(`${name}: --${token} ${value} on --bg ${bg} = ${ratio.toFixed(2)}:1`);
    console.log(`${name.padEnd(5)} --${token.padEnd(15)} ${ratio.toFixed(2)}:1 ${ok ? "AA" : "FAIL"}`);
  }
  const accentInk = contrast(theme["accent-ink"], theme.accent);
  console.log(`${name.padEnd(5)} --accent-ink on --accent ${accentInk.toFixed(2)}:1`);
  if (accentInk < 4.5) failures.push(`${name}: --accent-ink on --accent = ${accentInk.toFixed(2)}:1`);
}

// The published /report page is a separate document with its own palette. It
// shipped a #8a867c "--faint" that measured 3.30:1 on its background and only
// surfaced in a browser audit, so its tokens are checked here too.
const REPORT = path.join(HERE, "..", "public", "report.html");
const reportHtml = readFileSync(REPORT, "utf8");
const reportTheme = tokensFrom(reportHtml, ":root {");
const reportPairs = [
  ["ink", "bg"],
  ["ink", "card"],
  ["muted", "bg"],
  ["faint", "bg"],
  ["faint", "card"],
  ["accent", "bg"],
  ["green", "bg"],
];
for (const [fg, bgName] of reportPairs) {
  const value = reportTheme[fg];
  const bg = reportTheme[bgName];
  if (!value?.startsWith("#") || !bg?.startsWith("#")) {
    failures.push(`report: --${fg} or --${bgName} is not a hex color`);
    continue;
  }
  const ratio = contrast(value, bg);
  const ok = ratio >= 4.5;
  if (!ok) failures.push(`report: --${fg} ${value} on --${bgName} ${bg} = ${ratio.toFixed(2)}:1`);
  console.log(`report --${fg.padEnd(10)} on --${bgName.padEnd(5)} ${ratio.toFixed(2)}:1 ${ok ? "AA" : "FAIL"}`);
}

if (failures.length) {
  console.error("\ncontrast failed:\n  " + failures.join("\n  "));
  process.exit(1);
}
console.log("\ncontrast ok: every text token clears 4.5:1 in both themes");
