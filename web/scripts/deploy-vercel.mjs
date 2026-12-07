/**
 * Publish web/dist to Vercel without the Vercel CLI.
 *
 * The CLI downloads a platform binary at runtime (it hangs behind a corporate
 * proxy and adds a 30s install to every CI run), so this script talks to the
 * same public API directly: it uploads the built files in one request, then
 * waits for the deployment to become READY and fails loudly otherwise.
 *
 *   VERCEL_TOKEN=... node scripts/deploy-vercel.mjs
 *   VERCEL_TOKEN=... node scripts/deploy-vercel.mjs --dry-run
 */
import { readdir, readFile, stat } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const DIST = path.join(HERE, "..", "dist");

const TOKEN = process.env.VERCEL_TOKEN;
const TEAM = process.env.VERCEL_TEAM_ID || "team_6uOQqnllbisPgVoae7DGcQTf";
const PROJECT = process.env.VERCEL_PROJECT_ID || "prj_yrhVFpgo74qcutdvUz9k3W1ZaM5R";
const NAME = process.env.VERCEL_PROJECT_NAME || "trendpilot";
const API = "https://api.vercel.com";
const DRY = process.argv.includes("--dry-run");
// 54 files at ~1.2MB is normal; anything past 2000 files means a build leaked
// node_modules into dist and the upload would be rejected anyway.
const MAX_FILES = 2000;

if (!TOKEN && !DRY) {
  console.error("VERCEL_TOKEN is not set");
  process.exit(1);
}

async function walk(dir, root, out) {
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      await walk(full, root, out);
    } else {
      const rel = path.relative(root, full).split(path.sep).join("/");
      out.push({ file: rel, data: (await readFile(full)).toString("base64"), encoding: "base64" });
    }
  }
  return out;
}

async function api(url, init = {}) {
  const response = await fetch(`${API}${url}`, {
    ...init,
    headers: {
      Authorization: `Bearer ${TOKEN}`,
      "Content-Type": "application/json",
      ...(init.headers || {}),
    },
  });
  const text = await response.text();
  let body = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = { raw: text.slice(0, 400) };
  }
  if (!response.ok) {
    const detail = body?.error?.message || body?.message || text.slice(0, 400);
    throw new Error(`${init.method || "GET"} ${url} -> HTTP ${response.status}: ${detail}`);
  }
  return body;
}

const exists = await stat(DIST).then(() => true).catch(() => false);
if (!exists) {
  console.error(`no build at ${DIST}; run \`npm run build\` first`);
  process.exit(1);
}

const files = await walk(DIST, DIST, []);
const bytes = files.reduce((sum, entry) => sum + entry.data.length * 0.75, 0);
if (files.length === 0) {
  console.error("dist is empty");
  process.exit(1);
}
if (files.length > MAX_FILES) {
  console.error(`dist has ${files.length} files (limit ${MAX_FILES}); did node_modules get copied in?`);
  process.exit(1);
}
console.log(`uploading ${files.length} files (${(bytes / 1048576).toFixed(2)} MB) to ${NAME}`);

if (DRY) {
  console.log("dry run: nothing sent");
  process.exit(0);
}

const deployment = await api(`/v13/deployments?teamId=${TEAM}&forceNew=1`, {
  method: "POST",
  body: JSON.stringify({
    name: NAME,
    project: PROJECT,
    target: "production",
    files,
    projectSettings: { framework: null, buildCommand: null, outputDirectory: null, installCommand: null },
  }),
});

const id = deployment.id;
console.log(`deployment ${id} (${deployment.url}) created`);

const deadline = Date.now() + 6 * 60 * 1000;
let state = deployment.readyState || deployment.status;
while (state !== "READY" && state !== "ERROR" && state !== "CANCELED") {
  if (Date.now() > deadline) {
    console.error(`deployment ${id} still ${state} after 6 minutes`);
    process.exit(1);
  }
  await new Promise((resolve) => setTimeout(resolve, 4000));
  const current = await api(`/v13/deployments/${id}?teamId=${TEAM}`);
  state = current.readyState || current.status;
  process.stdout.write(`\r${id}: ${state}      `);
}

if (state !== "READY") {
  console.error(`\ndeployment ${id} ended ${state}`);
  process.exit(1);
}

const aliases = deployment.alias || [];
console.log(`\nready: https://${deployment.url}${aliases.length ? ` (aliases: ${aliases.join(", ")})` : ""}`);
