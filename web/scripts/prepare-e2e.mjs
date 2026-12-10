// axe-core is injected from the same origin because the app ships a CSP with
// `script-src 'self'`; an inline injection is blocked. Copying the file into
// dist keeps the check real without loosening the policy.
import { copyFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const from = join(here, "..", "node_modules", "axe-core", "axe.min.js");
const to = join(here, "..", "dist", "axe.min.js");

copyFileSync(from, to);
console.log("e2e: axe.min.js copied into dist");
