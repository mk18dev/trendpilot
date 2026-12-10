#!/usr/bin/env node
/**
 * PWA shell gate.
 *
 * Checks the parts that are easy to break silently: the manifest is valid and
 * its icons exist at the declared size, the shell worker has a versioned cache
 * with the core files, and index.html still links the manifest and icons.
 */
import { readFileSync, existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const WEB = path.join(HERE, "..");
const PUBLIC = path.join(WEB, "public");

const pngSize = (file) => {
  const buf = readFileSync(file);
  if (buf.toString("ascii", 1, 4) !== "PNG") return null;
  return { width: buf.readUInt32BE(16), height: buf.readUInt32BE(20) };
};

const failures = [];
const manifest = JSON.parse(readFileSync(path.join(PUBLIC, "manifest.webmanifest"), "utf8"));

for (const key of ["name", "short_name", "start_url", "scope", "display", "lang", "dir"]) {
  if (!manifest[key]) failures.push(`manifest: missing ${key}`);
}
if (manifest.display !== "standalone") failures.push(`manifest: display is ${manifest.display}`);
for (const icon of manifest.icons ?? []) {
  const file = path.join(PUBLIC, icon.src.replace(/^\.\//, ""));
  if (!existsSync(file)) {
    failures.push(`manifest: icon missing ${icon.src}`);
    continue;
  }
  const size = pngSize(file);
  const [w, h] = String(icon.sizes).split("x").map(Number);
  if (!size || size.width !== w || size.height !== h) {
    failures.push(`manifest: ${icon.src} is ${size ? `${size.width}x${size.height}` : "not a PNG"}, declared ${icon.sizes}`);
  }
}
const maskable = (manifest.icons ?? []).some((icon) => icon.purpose === "maskable");
if (!maskable) failures.push("manifest: no maskable icon");

const worker = readFileSync(path.join(PUBLIC, "sw.js"), "utf8");
const version = worker.match(/const VERSION = "([^"]+)"/)?.[1] ?? "";
if (!/^tp-react-v\d+$/.test(version)) failures.push(`sw: unexpected cache version ${version || "(none)"}`);
for (const core of ["./", "./index.html", "./manifest.webmanifest", "./icons/icon-192.png", "./icons/icon-512.png"]) {
  if (!worker.includes(`"${core}"`)) failures.push(`sw: CORE is missing ${core}`);
}
if (!worker.includes("networkFirst") || !worker.includes("cacheFirst")) {
  failures.push("sw: both network-first (data) and cache-first (assets) strategies must exist");
}

const html = readFileSync(path.join(WEB, "index.html"), "utf8");
for (const [needle, label] of [
  ['rel="manifest"', "manifest link"],
  ['rel="apple-touch-icon"', "apple touch icon"],
  ['name="theme-color"', "theme color"],
  ['http-equiv="Content-Security-Policy"', "CSP meta"],
  ['lang="fa"', "language"],
  ['dir="rtl"', "direction"],
]) {
  if (!html.includes(needle)) failures.push(`index.html: missing ${label}`);
}

console.log(`manifest icons ${manifest.icons?.length ?? 0} · sw ${version} · index links ok`);
if (failures.length) {
  console.error("\npwa failed:\n  " + failures.join("\n  "));
  process.exit(1);
}
console.log("pwa ok");
